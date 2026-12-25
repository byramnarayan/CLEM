"""Turns errors into a clear answer for the user, and writes the reason in the backend terminal.

An error that is not listed here is a bug: FastAPI answers 500, and the terminal shows the full traceback.
"""
import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError

from app.core.errors import ClemError

log = logging.getLogger("clem.errors")
LOCK_NOT_FREE = "55P03"  # another change took longer than the lock may wait


def add_error_answers(app: FastAPI) -> None:
    app.add_exception_handler(ClemError, _known_error)
    app.add_exception_handler(RequestValidationError, _bad_request)
    app.add_exception_handler(OperationalError, _database_away)
    app.add_exception_handler(InterfaceError, _database_away)


def _known_error(request: Request, error: ClemError) -> JSONResponse:
    return _answer(request, error.status, error.message, error.code, getattr(error, "details", {}))


def _bad_request(request: Request, error: RequestValidationError) -> JSONResponse:
    first = error.errors()[0]
    field = ".".join(str(p) for p in first["loc"][1:])
    return _answer(request, 422, f"Please check {field or 'the request'}: {first['msg']}.", "bad_request")


def _database_away(request: Request, error: Exception) -> JSONResponse:
    if getattr(getattr(error, "orig", None), "sqlstate", None) == LOCK_NOT_FREE:
        return _answer(request, 503, "CLEM is busy with another change. Please try again.", "busy")
    log.error("Database problem: %s", str(getattr(error, "orig", error)).strip())
    return _answer(request, 503, "The database cannot be reached right now. Please try again.", "database_away")


def _answer(request: Request, status: int, message: str, code: str, details: dict | None = None) -> JSONResponse:
    log.warning("%s %s was refused (%s, %s): %s", request.method, request.url.path, status, code, message)
    return JSONResponse(jsonable_encoder({**(details or {}), "message": message, "code": code}), status_code=status)
