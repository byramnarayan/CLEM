"""CLEM: one FastAPI app with the API and the background worker. The screens are the Next.js app in frontend/."""
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from sqlalchemy.exc import OperationalError

from app.api.errors import add_error_answers
from app.api.routes import auth, cases, learning, overview, settings, uploads
from app.api.v1.router import FEATURE_ROUTERS
from app.core.logging import setup_logging
from app.core.shutdown import listen_for_stop
from app.estimates.flows.chronos import chronos
from app.setup import prepare
from app.worker.scheduler import scheduler

log = logging.getLogger("clem")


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
    listen_for_stop()
    log.info("The database, the forecast and the clock are ready")
    yield
    scheduler.stop()


app = FastAPI(title="CLEM", description="Cash and liquidity exception management", lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

api = APIRouter(prefix="/api")
for part in (
    auth, cases, overview, uploads, FEATURE_ROUTERS["stress"], FEATURE_ROUTERS["value"],
    FEATURE_ROUTERS["checks"], FEATURE_ROUTERS["proof"], learning, settings, FEATURE_ROUTERS["simulator"],
):
    api.include_router(getattr(part, "router", part))
app.include_router(api)
add_error_answers(app)


@app.middleware("http")
async def safe_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@app.get("/", include_in_schema=False)
def backend_only() -> dict:
    return {"message": "The CLEM backend is running. The screens run separately: "
                       "in the frontend folder, run npm run dev, then open http://localhost:3000.",
            "api_list": "/api/docs"}
