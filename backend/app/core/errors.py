"""API errors with a stable code the frontend can translate.

The JSON stays {"detail": "<Albanian message>"} (so existing clients keep
working) plus "code": e.g. {"detail": "Kërkesa nuk u gjet", "code": "kerkesa_not_found"}.
Optional `extra` fields are added next to them (e.g. the missing fields of an
incomplete procesverbal).
The frontend shows its own translation of the code (frontend/src/locales,
key errors.<code>) and falls back to the Albanian detail.
"""

import logging

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, OperationalError

log = logging.getLogger("inspektorati")

SERVER_ERROR = "Ndodhi një gabim në server. Provoni përsëri."
DB_UNAVAILABLE = "Baza e të dhënave nuk përgjigjet për momentin. Provoni përsëri pas pak."


class ApiError(HTTPException):
    def __init__(self, status_code, code, message, headers=None, extra=None):
        super().__init__(status_code=status_code, detail=message, headers=headers)
        self.code = code
        self.extra = extra or {}


async def api_error_handler(request, error: ApiError):
    return JSONResponse({"detail": error.detail, "code": error.code, **error.extra}, status_code=error.status_code,
                        headers=error.headers)


async def unexpected_errors(request, call_next):
    """An error no route handled (STEP 37): JSON with a code the frontend translates, never a stack trace,
    and inside the CORS layer so the browser can read it (a bare 500 reaches the page as "no connection").
    The database down → 503 db_unavailable; anything else → 500 server_error. Logged in full here."""
    try:
        return await call_next(request)
    except Exception as error:  # noqa: BLE001
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        lost = isinstance(error, OperationalError) or (isinstance(error, DBAPIError) and error.connection_invalidated)
        if lost:
            return JSONResponse({"detail": DB_UNAVAILABLE, "code": "db_unavailable"}, status_code=503,
                                headers={"Retry-After": "10"})
        return JSONResponse({"detail": SERVER_ERROR, "code": "server_error"}, status_code=500)
