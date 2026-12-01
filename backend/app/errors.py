import logging
import re
import uuid

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings
from app.db import DatabaseBusy
from app.logging import correlation_id_var

log = logging.getLogger(__name__)

_VALID_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
_HTTP_CODES = {
    400: "bad_request",
    404: "not_found",
    405: "method_not_allowed",
    422: "validation_error",
}


class ApiError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: object | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.headers = headers
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


def file_too_large() -> ApiError:
    """The 413 for an upload past MAX_UPLOAD_MB; `max` lets the client state the limit."""
    settings = get_settings()
    return ApiError(
        "file_too_large",
        f"The file exceeds the {settings.max_upload_mb} MB limit",
        413,
        {"size_bytes": None, "max": settings.max_upload_bytes},
    )


def error_body(
    code: str, message: str, correlation_id: str, details: object | None = None
) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "correlation_id": correlation_id,
            "details": details,
        }
    }


def _respond(
    request: Request,
    status: int,
    code: str,
    message: str,
    details: object | None = None,
    headers: dict[str, str] | None = None,
):
    cid = request.state.correlation_id
    return JSONResponse(
        error_body(code, message, cid, details),
        status_code=status,
        headers={**(headers or {}), "X-Correlation-ID": cid},
    )


def _validation_details(exc: RequestValidationError) -> list[dict]:
    return [
        {
            "path": ".".join(str(p) for p in e["loc"]),
            "message": e["msg"],
            "code": e["type"],
        }
        for e in exc.errors()
    ]


def install_error_handling(app: FastAPI) -> None:
    @app.middleware("http")
    async def correlation_middleware(request: Request, call_next):
        # Client ids are only trusted when they are short and plain (log injection).
        cid = request.headers.get("X-Correlation-ID", "")
        if not _VALID_ID.fullmatch(cid):
            cid = str(uuid.uuid4())
        request.state.correlation_id = cid
        token = correlation_id_var.set(cid)
        try:
            response = await call_next(request)
        finally:
            correlation_id_var.reset(token)
        response.headers["X-Correlation-ID"] = cid
        return response

    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError):
        return _respond(
            request, exc.status_code, exc.code, exc.message, exc.details, exc.headers
        )

    @app.exception_handler(DatabaseBusy)
    async def _database_busy(request: Request, exc: DatabaseBusy):
        return _respond(
            request,
            503,
            "database_busy",
            "The database is busy, retry shortly",
            headers={"Retry-After": "1"},
        )

    @app.exception_handler(httpx.TransportError)
    async def _vector_store_unavailable(request: Request, exc: httpx.TransportError):
        log.warning("vector store unreachable: %s", exc)
        return _respond(
            request,
            503,
            "vector_store_unavailable",
            "The vector store is unreachable, retry shortly",
            headers={"Retry-After": "1"},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 413:  # max_body_size cut the request off while streaming
            return await _api_error(request, file_too_large())
        code = _HTTP_CODES.get(exc.status_code, "http_error")
        return _respond(request, exc.status_code, code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        return _respond(
            request,
            422,
            "validation_error",
            "Request validation failed",
            _validation_details(exc),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        # Runs in ServerErrorMiddleware, outside the correlation middleware: restore the id.
        token = correlation_id_var.set(request.state.correlation_id)
        try:
            log.error("unhandled error", exc_info=exc)
        finally:
            correlation_id_var.reset(token)
        return _respond(request, 500, "internal_error", "Internal server error")
