import re
import time
from math import ceil

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import get_settings
from app.errors import error_body

# Paid or CPU-heavy POSTs; every other write is `write`, every GET `read`.
EXPENSIVE = tuple(
    re.compile(f"/api/v1/{path}")
    for path in (
        "knowledge-bases/[^/]+/(documents|sample-document|ingestion-matrix|diagnostic-baseline)",
        "documents/[^/]+/(ingest|versions)",
        "pipeline-runs/[^/]+/retry",
        "retrieval/search",
        "conversations/[^/]+/messages(/[^/]+/retry)?",
        "experiments/[^/]+/(run|judge)",
        "partition-samples",
        "embeddings/models(/download)?",
        "embeddings/connections(/[^/]+/test)?",
    )
)
# File uploads: CappedRoute cuts these off at the upload cap while they stream to disk.
UPLOAD = re.compile(
    "/api/v1/(knowledge-bases/[^/]+/documents|evaluation-datasets/import)"
)
EXEMPT = {"/api/v1/health", "/api/v1/ready"}  # compose healthchecks poll these

# (client host, class) -> (tokens, last refill time).
# shortcut: per process, one entry per client, no eviction; upgrade is a shared store.
buckets: dict[tuple[str, str], tuple[float, float]] = {}


def route_class(method: str, path: str) -> str | None:
    if path in EXEMPT:
        return None
    if method in ("GET", "HEAD", "OPTIONS"):
        return "read"
    if method == "POST" and any(rx.fullmatch(path) for rx in EXPENSIVE):
        return "expensive"
    return "write"


class RateLimitMiddleware:
    """Token bucket per client host and route class (429 + Retry-After), and a byte cap on every body but a file upload (413)."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        settings = get_settings()
        cid = scope.get("state", {}).get("correlation_id", "")

        async def refuse(
            status: int, code: str, message: str, details=None, headers=None
        ):
            response = JSONResponse(
                error_body(code, message, cid, details),
                status_code=status,
                headers={**(headers or {}), "X-Correlation-ID": cid},
            )
            await response(scope, receive, send)

        cls = route_class(scope["method"], scope["path"])
        if cls is not None:
            limit = getattr(settings, f"rate_limit_{cls}_per_min")
            now = time.monotonic()
            key = (scope["client"][0] if scope.get("client") else "unknown", cls)
            tokens, last = buckets.get(key, (limit, now))
            tokens = min(limit, tokens + (now - last) * limit / 60)
            if tokens < 1:
                wait = ceil((1 - tokens) * 60 / limit)
                return await refuse(
                    429,
                    "rate_limited",
                    "Too many requests, retry shortly.",
                    headers={"Retry-After": str(wait)},
                )
            buckets[key] = (tokens - 1, now)

        # By route, not by Content-Type: FastAPI reads the whole body whatever type the client claims.
        if scope["method"] == "POST" and UPLOAD.fullmatch(scope["path"]):
            return await self.app(scope, receive, send)
        # Buffer the (capped) body here: an error raised from `receive` inside FastAPI is swallowed into a 400.
        cap = settings.max_json_body_bytes
        messages: list[Message] = []
        size = 0
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            size += len(message.get("body", b""))
            if size > cap:
                return await refuse(
                    413,
                    "payload_too_large",
                    "The request body is too large.",
                    {"max": cap},
                )
            messages.append(message)
            more = message.get("more_body", False)

        async def replay() -> Message:
            return messages.pop(0) if messages else await receive()

        await self.app(scope, replay, send)
