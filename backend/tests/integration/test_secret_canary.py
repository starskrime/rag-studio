# ruff: noqa: F811
"""A fake OPENAI_API_KEY set by the test must reach no log, API body, export, database row or stored file."""

import json
import logging
import secrets
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.ai import FAIL_MARKER
from app.config import get_settings
from app.db import session_scope
from app.ingestion.pipeline import launch_run
from app.models import Conversation, RetrievalRun, RunSnapshot
from tests.integration.test_chat_flow import ask, conv  # noqa: F401
from tests.integration.test_evaluation_results import aligned
from tests.integration.test_experiment_create_api import case
from tests.integration.test_experiment_run import (  # noqa: F401
    api,
    calls,
    embedder,
    variant,
)
from tests.integration.test_judge import judge
from tests.integration.test_pipeline_recovery import (  # noqa: F401
    _launch,
    _run,
    _stages,
    _wait,
)

READ_ROUTES = [
    "/settings/status",
    "/config-schema",
    "/config-profiles",
    "/prompts",
    "/prompt-defaults",
    "/overview/ingestion",
    "/evaluation/overview",
    "/experiments",
    "/embeddings/connections",
    "/embeddings/models",
    "/embeddings/runtime",
]


@pytest.fixture
def canary(monkeypatch) -> str:
    """A fake key in the environment (so every spawned process inherits it); the real key is never read."""
    key = f"sk-canary-{secrets.token_hex(8)}"
    monkeypatch.setenv("OPENAI_API_KEY", key)
    monkeypatch.setenv("RAG_FAKE_AI", "1")
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    assert get_settings().openai_api_key.get_secret_value() == key
    return key


def database_dump(path: Path) -> str:
    with sqlite3.connect(path) as db:
        return "\n".join(db.iterdump())


def assert_no_canary(key: str, surfaces: dict[str, str], storage_root: Path) -> None:
    """Fail naming every surface (log, body, export, database dump, stored file) that holds the key or its random part."""
    files = {
        str(p): p.read_bytes().decode("utf-8", "ignore")
        for p in storage_root.rglob("*")
        if p.is_file()
    }
    parts = (key, key.rsplit("-", 1)[1])
    leaks = [
        name
        for name, text in {**surfaces, **files}.items()
        if any(part in text for part in parts)
    ]
    assert not leaks and surfaces and files, leaks


def test_key_stays_out_of_every_output_of_chat_and_experiment(
    api, env, conv, variant, calls, canary, caplog, storage_root, sqlite_env
):
    """One chat turn, one failed chat turn, one experiment with a failed case and its judge leave the key in no surface."""
    caplog.set_level(logging.DEBUG)
    ask(conv)
    failed = ask(conv, f"boom {FAIL_MARKER}")
    assert failed.status == "failed"
    experiment_id = aligned(
        api, env, variant, cases=[case("ok"), case("bad", question=f"x {FAIL_MARKER}")]
    )
    judge(api, experiment_id)
    with session_scope() as s:
        snapshots = list(s.scalars(select(RunSnapshot.id)))
        runs = list(s.scalars(select(RetrievalRun.id)))
        conversation = s.scalar(select(Conversation.id))
    assert snapshots and runs
    routes = [
        *READ_ROUTES,
        f"/config-versions/{env}",
        f"/conversations/{conversation}/messages",
        f"/experiments/{experiment_id}",
        f"/experiments/{experiment_id}/results",
        f"/experiments/{experiment_id}/results?view=aggregate",
        *[f"/snapshots/{i}" for i in snapshots],
        *[f"/retrieval-runs/{i}" for i in runs],
        *[
            f"/experiments/{experiment_id}/export?format={f}&level={lv}"
            for f in ("csv", "json", "markdown")
            for lv in ("aggregate", "cases")
        ],
    ]
    bodies = {}
    for route in routes:
        r = api.get(f"/api/v1{route}")
        assert r.status_code == 200, (route, r.text)
        bodies[f"GET {route}"] = r.text
    assert_no_canary(
        canary,
        {**bodies, "logs": caplog.text, "database": database_dump(sqlite_env)},
        storage_root,
    )


def test_key_stays_out_of_real_process_logs_and_failed_runs(
    env, canary, start_api, start_worker, storage_root, sqlite_env, tmp_path
):
    """A real API and worker complete one ingestion and fail another; their logs, bodies, database and files hold no key."""
    control = storage_root / "test-stages" / "embed.json"
    control.parent.mkdir(parents=True)
    ok = _launch(env)
    base = start_api()
    start_worker()
    _wait(lambda: _run(ok).status == "completed", "the run to complete")
    control.write_text(json.dumps({"fail": True}))
    bad = launch_run(
        document_version_id="v1", config_version_id=env, idempotency_key="bad"
    )[0].id
    _wait(lambda: _run(bad).status == "failed", "the run to fail")
    bodies = {}
    for route in (
        "/settings/status",
        f"/config-versions/{env}",
        *[f"/pipeline-runs/{i}{tail}" for i in (ok, bad) for tail in ("", "/stages")],
    ):
        r = httpx.get(base + route)
        assert r.status_code == 200, (route, r.text)
        bodies[f"GET {route}"] = r.text
    logs = {p.name: p.read_text(errors="ignore") for p in tmp_path.glob("*.log")}
    assert {"api.log", "worker-0.log"} <= logs.keys()
    assert_no_canary(
        canary,
        {**bodies, **logs, "database": database_dump(sqlite_env)},
        storage_root,
    )


@pytest.fixture
def embedding_server():
    """An OpenAI-compatible embedding server; once `reject` is set it answers 401 and echoes the key, as providers do."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            key = self.headers["Authorization"]
            self.server.seen.append(key)
            body = (
                {"error": {"message": f"Incorrect API key provided: {key}"}}
                if self.server.reject
                else {
                    "object": "list",
                    "model": "m",
                    "data": [{"object": "embedding", "index": 0, "embedding": [0.5]}],
                    "usage": {"prompt_tokens": 1, "total_tokens": 1},
                }
            )
            self.send_response(401 if self.server.reject else 200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *args):
            """Silence the default stderr line."""

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.reject, server.seen = False, []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def test_connection_key_stays_in_its_own_table(
    api, canary, embedding_server, monkeypatch, caplog, sqlite_env
):
    """An embedding connection's key, accepted or rejected, is in no body or log and in no table but its own."""
    monkeypatch.setenv("RAG_FAKE_AI", "0")
    get_settings.cache_clear()
    caplog.set_level(logging.DEBUG)
    url = "/api/v1/embeddings/connections"
    row = {
        "name": "canary",
        "base_url": f"http://127.0.0.1:{embedding_server.server_port}/v1",
        "model": "m",
        "api_key": canary,
    }
    replies = [
        (201, api.post(url, json=row)),
        (409, api.post(url, json=row)),
        (422, api.post(url, json={**row, "name": "Not Valid"})),
        (200, api.post(f"{url}/canary/test")),
        (200, api.get(url)),
    ]
    embedding_server.reject = True
    replies += [
        (422, api.post(f"{url}/canary/test")),
        (422, api.post(url, json={**row, "name": "rejected"})),
    ]
    assert [r.status_code for _, r in replies] == [status for status, _ in replies]
    assert set(embedding_server.seen) == {f"Bearer {canary}"}
    own, rest = [], []
    for line in database_dump(sqlite_env).splitlines():
        (own if 'INSERT INTO "embedding_connections"' in line else rest).append(line)
    assert canary in "".join(own)
    for text in (*(r.text for _, r in replies), caplog.text, "\n".join(rest)):
        assert canary not in text
