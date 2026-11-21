"""API errors with a stable code the frontend can translate.

The JSON stays {"detail": "<Albanian message>"} (so existing clients keep
working) plus "code": e.g. {"detail": "Kërkesa nuk u gjet", "code": "kerkesa_not_found"}.
Optional `extra` fields are added next to them (e.g. the missing fields of an
incomplete procesverbal).
The frontend shows its own translation of the code (frontend/src/locales,
key errors.<code>) and falls back to the Albanian detail.
"""

from fastapi import HTTPException
from fastapi.responses import JSONResponse


class ApiError(HTTPException):
    def __init__(self, status_code, code, message, headers=None, extra=None):
        super().__init__(status_code=status_code, detail=message, headers=headers)
        self.code = code
        self.extra = extra or {}


async def api_error_handler(request, error: ApiError):
    return JSONResponse({"detail": error.detail, "code": error.code, **error.extra}, status_code=error.status_code,
                        headers=error.headers)
