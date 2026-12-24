"""CLEM: one FastAPI app that serves the API, the screens and the background worker."""
import logging
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import InterfaceError, OperationalError

from app.api.routes import auth, cases, checks, demo, learning, overview, proof, settings, stress, uploads, value
from app.core.errors import ClemError, NotFound
from app.core.logging import setup_logging
from app.estimates.flows.chronos import chronos
from app.setup import prepare
from app.worker.scheduler import scheduler

log = logging.getLogger("clem")
# Some Windows computers have the wrong type for these files, and the browser then refuses them.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
SCREENS = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    try:
        prepare()
    except OperationalError as error:
        reason = str(error.orig).strip().splitlines()[-1]
        raise SystemExit(f"CLEM cannot reach the database. Check DATABASE_URL in the .env file. ({reason})") from None
    chronos.start()
    scheduler.start()
    log.info("CLEM is ready")
    yield
    scheduler.stop()


app = FastAPI(title="CLEM", description="Cash and liquidity exception management", lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

api = APIRouter(prefix="/api")
for part in (auth, cases, overview, uploads, stress, value, checks, proof, learning, settings, demo):
    api.include_router(part.router)
app.include_router(api)


@app.exception_handler(ClemError)
def known_error(_: Request, error: ClemError) -> JSONResponse:
    return JSONResponse({"message": error.message, "code": error.code}, status_code=error.status)


@app.exception_handler(RequestValidationError)
def bad_request(_: Request, error: RequestValidationError) -> JSONResponse:
    first = error.errors()[0]
    field = ".".join(str(p) for p in first["loc"][1:])
    return JSONResponse({"message": f"Please check {field or 'the request'}: {first['msg']}.", "code": "bad_request"},
                        status_code=422)


@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
def database_away(_: Request, error: Exception) -> JSONResponse:
    log.error("Database problem: %s", type(error).__name__)
    return JSONResponse({"message": "The database cannot be reached right now. Please try again.",
                         "code": "database_away"}, status_code=503)


@app.middleware("http")
async def safe_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


if SCREENS.exists():
    app.mount("/assets", StaticFiles(directory=SCREENS / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def screens(path: str) -> FileResponse:
        """Every other address opens the app. The app then shows the right page."""
        if path.startswith("api/"):
            raise NotFound("This address")
        file = (SCREENS / path).resolve()
        inside = file.is_relative_to(SCREENS) and file.is_file()
        return FileResponse(file if inside else SCREENS / "index.html")
