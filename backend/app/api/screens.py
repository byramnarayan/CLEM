"""Sends the built screens from FastAPI. Only Docker uses this: it sets SERVE_SCREENS=true.

On your own computer the screens run separately, with "npm run dev" in the frontend folder.
"""
import mimetypes
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import ROOT, get_settings
from app.core.errors import NotFound

BUILT_SCREENS = ROOT / "frontend" / "dist"
# Some Windows computers have the wrong type for these files, and the browser then refuses them.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")


def add_screens(app: FastAPI) -> None:
    if get_settings().serve_screens:
        _send_built_screens(app, BUILT_SCREENS)
    else:
        _say_where_screens_are(app)


def _say_where_screens_are(app: FastAPI) -> None:
    @app.get("/", include_in_schema=False)
    def backend_only() -> dict:
        return {"message": "The CLEM backend is running. The screens run separately: "
                           "in the frontend folder, run npm run dev, then open http://localhost:5173.",
                "api_list": "/api/docs"}


def _send_built_screens(app: FastAPI, folder: Path) -> None:
    if not (folder / "index.html").exists():
        raise RuntimeError(f"SERVE_SCREENS is on, but {folder} is empty. Run npm run build in the frontend folder.")
    app.mount("/assets", StaticFiles(directory=folder / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def screens(path: str) -> FileResponse:
        """Every other address opens the app. The app then shows the right page."""
        if path.startswith("api/"):
            raise NotFound("This address")
        file = (folder / path).resolve()
        inside = file.is_relative_to(folder) and file.is_file()
        return FileResponse(file if inside else folder / "index.html")
