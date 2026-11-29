import logging
import re
import uuid
from collections.abc import Sequence

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logging import correlation_id_var

log = logging.getLogger(__name__)

_VALID_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
_HTTP_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    422: "validation_error",
}


class ApiError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: object | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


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
        headers={"X-Correlation-ID": cid, **(headers or {})},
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


def install_error_handling(app: FastAPI, cors_origins: Sequence[str] = ()) -> None:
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
        return _respond(request, exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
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
        # This handler runs outside the correlation middleware (and outside
        # CORSMiddleware), so restore the id for the log line and add CORS by hand.
        token = correlation_id_var.set(request.state.correlation_id)
        try:
            log.error("unhandled error", exc_info=exc)
        finally:
            correlation_id_var.reset(token)
        origin = request.headers.get("Origin")
        cors = {}
        if origin and origin in cors_origins:
            cors = {
                "Access-Control-Allow-Origin": origin,
                "Access-Control-Expose-Headers": "X-Correlation-ID",
                "Vary": "Origin",
            }
        return _respond(
            request, 500, "internal_error", "Internal server error", headers=cors
        )
