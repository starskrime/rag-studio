import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app import limits
from app.config import get_settings
from app.errors import install_error_handling


@pytest.fixture
def make_client(monkeypatch):
    """A tiny app behind the limiter and the shared error handling; env sets the limits."""

    def make(host: str = "10.0.0.1", **env: str) -> TestClient:
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        get_settings.cache_clear()
        app = FastAPI()
        app.add_middleware(limits.RateLimitMiddleware)
        install_error_handling(app)

        @app.get("/api/v1/things")
        async def things():
            return {}

        @app.get("/api/v1/ready")
        async def ready():
            return {}

        @app.post("/api/v1/retrieval/search")
        async def search():
            return {}

        @app.post("/api/v1/echo")
        @app.post("/api/v1/knowledge-bases/{kb}/documents")
        async def echo(request: Request):
            return {"size": len(await request.body())}

        return TestClient(app, client=(host, 1234))

    limits.buckets.clear()
    yield make
    limits.buckets.clear()


@pytest.mark.parametrize(
    ("method", "path", "expected"),
    [
        ("GET", "/api/v1/knowledge-bases", "read"),
        ("PUT", "/api/v1/prompts/x", "write"),
        ("PATCH", "/api/v1/prompts/x", "write"),
        ("DELETE", "/api/v1/documents/x", "write"),
        ("POST", "/api/v1/knowledge-bases", "write"),
        ("POST", "/api/v1/prompts/x/versions", "write"),
        ("POST", "/api/v1/knowledge-bases/k/documents", "expensive"),
        ("POST", "/api/v1/knowledge-bases/k/sample-document", "expensive"),
        ("POST", "/api/v1/documents/d/ingest", "expensive"),
        ("POST", "/api/v1/documents/d/versions", "expensive"),
        ("POST", "/api/v1/pipeline-runs/r/retry", "expensive"),
        ("POST", "/api/v1/retrieval/search", "expensive"),
        ("POST", "/api/v1/conversations/c/messages", "expensive"),
        ("POST", "/api/v1/experiments/e/run", "expensive"),
        ("POST", "/api/v1/experiments/e/judge", "expensive"),
        ("POST", "/api/v1/knowledge-bases/k/ingestion-matrix", "expensive"),
        ("POST", "/api/v1/knowledge-bases/k/diagnostic-baseline", "expensive"),
        ("POST", "/api/v1/conversations/c/messages/m/retry", "expensive"),
        ("POST", "/api/v1/partition-samples", "expensive"),
        ("POST", "/api/v1/embeddings/models", "expensive"),
        ("POST", "/api/v1/embeddings/models/download", "expensive"),
        ("POST", "/api/v1/embeddings/connections", "expensive"),
        ("POST", "/api/v1/embeddings/connections/c/test", "expensive"),
        ("DELETE", "/api/v1/embeddings/models/m", "write"),
        ("GET", "/api/v1/ready", None),
        ("GET", "/api/v1/health", None),
    ],
)
def test_route_class_table(method, path, expected):
    """Each route lands in its class; the compose healthchecks are exempt."""
    assert limits.route_class(method, path) == expected


def test_expensive_bucket_answers_429_with_envelope(make_client):
    """The call past the expensive budget is a 429 with Retry-After, the shared envelope and a correlation id."""
    with make_client(RATE_LIMIT_EXPENSIVE_PER_MIN="3") as c:
        codes = [c.post("/api/v1/retrieval/search").status_code for _ in range(3)]
        r = c.post("/api/v1/retrieval/search")
    assert codes == [200, 200, 200] and r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    error = r.json()["error"]
    assert error["code"] == "rate_limited" and error["message"]
    assert error["correlation_id"] == r.headers["X-Correlation-ID"]


def test_bucket_refills_over_time(make_client, monkeypatch):
    """A minute later the bucket has refilled and the client is served again."""
    now = [1000.0]
    monkeypatch.setattr(limits.time, "monotonic", lambda: now[0])
    with make_client(RATE_LIMIT_EXPENSIVE_PER_MIN="1") as c:
        assert (c.post("/api/v1/retrieval/search")).status_code == 200
        assert (c.post("/api/v1/retrieval/search")).status_code == 429
        now[0] += 61
        assert (c.post("/api/v1/retrieval/search")).status_code == 200


def test_clients_and_classes_have_separate_buckets(make_client):
    """Another host and the read class are unaffected by an exhausted expensive bucket."""
    with make_client("10.0.0.1", RATE_LIMIT_EXPENSIVE_PER_MIN="1") as a:
        a.post("/api/v1/retrieval/search")
        assert (a.post("/api/v1/retrieval/search")).status_code == 429
        assert (a.get("/api/v1/things")).status_code == 200
    with make_client("10.0.0.2") as b:
        assert (b.post("/api/v1/retrieval/search")).status_code == 200


def test_ready_is_never_limited(make_client):
    """Healthchecks poll /ready and must never be throttled."""
    with make_client(RATE_LIMIT_READ_PER_MIN="1") as c:
        assert all((c.get("/api/v1/ready")).status_code == 200 for _ in range(5))


@pytest.mark.parametrize(
    "headers",
    [
        {"content-type": "application/json"},
        {"content-type": "Application/JSON"},
        {"content-type": "text/plain"},
        {"content-type": "multipart/form-data; boundary=b"},
        {},
    ],
    ids=["json", "case", "text", "multipart", "none"],
)
def test_json_body_over_cap_is_413_by_length_and_when_chunked(make_client, headers):
    """A body over the cap is a 413 payload_too_large, declared or streamed, whatever Content-Type it claims."""
    with make_client(MAX_JSON_BODY_BYTES="100") as c:
        declared = c.post("/api/v1/echo", content=b"x" * 101, headers=headers)

        def stream():
            for _ in range(11):
                yield b"x" * 10

        chunked = c.post("/api/v1/echo", content=stream(), headers=headers)
    for r in (declared, chunked):
        assert r.status_code == 413
        assert r.json()["error"]["code"] == "payload_too_large"
        assert r.json()["error"]["details"] == {"max": 100}


def test_bodies_within_cap_and_uploads_pass(make_client):
    """A body one byte under the cap and a file upload over it are not refused."""
    with make_client(MAX_JSON_BODY_BYTES="100") as c:
        ok = c.post(
            "/api/v1/echo",
            content=b"x" * 99,
            headers={"content-type": "application/json"},
        )
        big = c.post(
            "/api/v1/knowledge-bases/kb/documents",
            content=b"x" * 500,
            headers={"content-type": "multipart/form-data"},
        )
    assert ok.json() == {"size": 99} and big.json() == {"size": 500}
