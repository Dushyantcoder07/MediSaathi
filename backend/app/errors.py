"""Error codes, the single JSON error shape, and the handlers that produce it.

Every error response looks like:
{"error": {"code": "...", "message": "...", "fields": [{"field": "...", "message": "..."}], "error_id": null}}
"""

import logging
import uuid
from enum import StrEnum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    VALIDATION_ERROR = "validation_error"
    NOT_FOUND = "not_found"
    REQUEST_ERROR = "request_error"
    INTERNAL_ERROR = "internal_error"


class AppError(Exception):
    """Raise this from services and routes to return a plain-language error to the client."""

    def __init__(
        self,
        code: ErrorCode | str,
        message: str,
        status_code: int = 400,
        fields: list[dict[str, str]] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.fields = fields or []


def error_response(
    status_code: int,
    code: ErrorCode | str,
    message: str,
    fields: list[dict[str, str]] | None = None,
    error_id: str | None = None,
) -> JSONResponse:
    body = {
        "error": {
            "code": str(code),
            "message": message,
            "fields": fields or [],
            "error_id": error_id,
        }
    }
    return JSONResponse(status_code=status_code, content=body)


def _field_name(location: tuple) -> str:
    parts = [str(p) for p in location if p not in ("body", "query", "path", "header", "cookie")]
    return ".".join(parts) or "request"


def register_error_handlers(app: FastAPI) -> None:
    """Install the handlers. Call this before adding CORS so CORS wraps 500 responses too."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError):
        return error_response(exc.status_code, exc.code, exc.message, exc.fields)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError):
        # Only field names and fixed messages are returned: never the submitted values,
        # and never the library's own error details.
        fields = [
            {
                "field": _field_name(err["loc"]),
                "message": "This field is required."
                if err["type"] == "missing"
                else "This value is not valid.",
            }
            for err in exc.errors()
        ]
        return error_response(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Some details are missing or not valid. Please check them and try again.",
            fields,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            return error_response(404, ErrorCode.NOT_FOUND, "We could not find what you asked for.")
        return error_response(
            exc.status_code, ErrorCode.REQUEST_ERROR, "The request could not be completed."
        )

    @app.middleware("http")
    async def handle_unexpected_error(request: Request, call_next):
        # A middleware (not an Exception handler) is used so that the 500 response still
        # passes through the CORS middleware and the browser can read it.
        try:
            return await call_next(request)
        except Exception:
            error_id = uuid.uuid4().hex[:12]
            logger.exception("Unexpected error (error_id=%s)", error_id)
            return error_response(
                500,
                ErrorCode.INTERNAL_ERROR,
                "Something went wrong on our side. Please try again in a moment.",
                error_id=error_id,
            )
