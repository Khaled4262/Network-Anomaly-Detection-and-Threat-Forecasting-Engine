"""Public error codes and messages.

Responses carry only what is written here. What actually went wrong goes to the
server log as an exception type and a code location, never the exception text:
library errors often quote the value they choked on, and that value came from a
submitted record.
"""
import logging
import os
import traceback

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("uvicorn.error")

# code: (HTTP status, message). The dashboard has its own wording for each code
# in src/frontend/src/api.js.
PUBLIC_ERRORS = {
    "model_not_ready": (503, "The model is not ready. Try again shortly."),
    "busy": (503, "The service is busy. Try again in a moment."),
    "request_too_large": (413, "The request is too large."),
    "scoring_failed": (500, "The record could not be scored. Try again later."),
    "results_unavailable": (503, "The test results are not available right now."),
    "internal_error": (500, "Something went wrong. Try again later."),
}
RETRY_AFTER = {"busy": "1"}


class ApiError(HTTPException):
    def __init__(self, code: str):
        status, message = PUBLIC_ERRORS[code]
        headers = {"Retry-After": RETRY_AFTER[code]} if code in RETRY_AFTER else None
        super().__init__(status_code=status, detail=message, headers=headers)
        self.code = code


def log_failure(what: str, error: BaseException) -> None:
    """Logs where an error happened and its type, without its text."""
    frames = traceback.extract_tb(error.__traceback__)
    where = " < ".join(f"{os.path.basename(f.filename)}:{f.lineno}" for f in reversed(frames[-4:]))
    logger.error("%s: %s at %s", what, type(error).__name__, where or "unknown")


async def api_error_handler(request: Request, error: ApiError) -> JSONResponse:
    return JSONResponse(
        {"code": error.code, "detail": error.detail}, status_code=error.status_code, headers=error.headers
    )


async def validation_error_handler(request: Request, error: RequestValidationError) -> JSONResponse:
    """Names each bad field and the rule it broke.

    FastAPI's default also echoes the submitted value, and cannot encode NaN.
    """
    detail = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in error.errors()]
    return JSONResponse({"code": "invalid_record", "detail": detail}, status_code=422)
