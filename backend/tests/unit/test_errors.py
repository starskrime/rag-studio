import logging
import uuid

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.db import DatabaseBusy
from app.logging import correlation_id_var
from app.main import api, app

router = APIRouter(prefix="/api/v1/_t")


class Body(BaseModel):
    name: str


@router.post("/body")
def post_body(body: Body):
    return {"name": body.name}


@router.get("/boom")
def boom():
    raise RuntimeError("secret-sk-abc")


@router.get("/busy")
def busy():
    raise DatabaseBusy("locked")


@router.get("/only-get")
def only_get():
    return {}


api.include_router(router)
client = TestClient(app, raise_server_exceptions=False)


def test_unknown_route_uses_envelope_and_echoes_correlation_id():
    """A 404 uses the error envelope and echoes a valid client correlation id."""
    r = client.get("/api/v1/nope", headers={"X-Correlation-ID": "abc"})
    assert r.status_code == 404
    assert r.json() == {
        "error": {
            "code": "not_found",
            "message": r.json()["error"]["message"],
            "correlation_id": "abc",
            "details": None,
        }
    }
    assert r.headers["X-Correlation-ID"] == "abc"


def test_validation_error_details_list():
    """422 bodies carry details as [{path, message, code}] (contract T02 parses)."""
    r = client.post("/api/v1/_t/body", json={})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "validation_error"
    assert err["details"] == [
        {
            "path": "body.name",
            "message": err["details"][0]["message"],
            "code": "missing",
        }
    ]
    assert isinstance(err["details"][0]["message"], str)


def test_malformed_json_and_wrong_method_use_envelope():
    """Bad JSON and a wrong method both return the envelope, not framework bodies."""
    r = client.post(
        "/api/v1/_t/body", content="{bad", headers={"Content-Type": "application/json"}
    )
    assert r.status_code in (400, 422)
    assert set(r.json()["error"]) == {"code", "message", "correlation_id", "details"}

    r = client.delete("/api/v1/_t/only-get")
    assert r.status_code == 405
    assert r.json()["error"]["code"] == "method_not_allowed"


def test_unhandled_exception_is_500_envelope_without_traceback():
    """Unhandled errors give a generic 500 envelope that leaks nothing."""
    r = client.get("/api/v1/_t/boom")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error"
    assert "RuntimeError" not in r.text
    assert "sk-abc" not in r.text
    cid = r.headers["X-Correlation-ID"]
    assert uuid.UUID(cid).version == 4
    assert r.json()["error"]["correlation_id"] == cid


@pytest.mark.parametrize("hostile", ["x" * 300, "bad id"])
def test_hostile_correlation_id_is_replaced(hostile):
    """Oversized or control-char ids are replaced by a fresh UUID4; absent ids get one."""
    r = client.get("/api/v1/nope", headers={"X-Correlation-ID": hostile})
    cid = r.headers["X-Correlation-ID"]
    assert cid != hostile
    assert uuid.UUID(cid).version == 4

    r = client.get("/api/v1/nope")
    assert uuid.UUID(r.headers["X-Correlation-ID"]).version == 4


def test_unhandled_error_log_carries_the_response_correlation_id():
    """The 500 log line is tagged with the same id the client received."""
    seen = []

    class Capture(logging.Handler):
        def emit(self, record):
            if record.getMessage() == "unhandled error":
                seen.append(correlation_id_var.get())

    handler = Capture()
    logging.getLogger().addHandler(handler)
    try:
        r = client.get("/api/v1/_t/boom")
    finally:
        logging.getLogger().removeHandler(handler)
    assert seen == [r.headers["X-Correlation-ID"]]


def test_500_envelope_carries_cors_headers_for_allowed_origin_only():
    """CORS wraps the app outside ServerErrorMiddleware, so 500s carry CORS for allowed origins."""
    r = client.get("/api/v1/_t/boom", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 500
    assert r.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"

    r = client.get("/api/v1/_t/boom", headers={"Origin": "http://evil.example"})
    assert "Access-Control-Allow-Origin" not in r.headers


def test_database_busy_is_503_with_retry_after():
    """DatabaseBusy maps to the 503 database_busy envelope with Retry-After."""
    r = client.get("/api/v1/_t/busy")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "database_busy"
    assert r.headers["Retry-After"] == "1"
    assert r.headers["X-Correlation-ID"] == r.json()["error"]["correlation_id"]
