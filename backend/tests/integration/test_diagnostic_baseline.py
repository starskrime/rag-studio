"""The diagnostic baseline route: raw-text-only runs for a KB's document versions, idempotent, scoped to the KB."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import session_scope
from app.main import app
from app.models import PipelineRun, RunSnapshot

API = "/api/v1/knowledge-bases/kb/diagnostic-baseline"


@pytest.fixture
def client(env, sent):
    """A TestClient over the seeded database with the broker mocked."""
    return TestClient(app)


def test_baseline_launches_diagnostic_runs_idempotently(client, env, sent):
    """AC14: each version gets a raw_text_only run with its own index key; repeating the call creates nothing."""
    body = {"document_version_ids": ["v0", "v1"], "config_version_id": env}
    first = client.post(API, json=body)
    again = client.post(API, json=body)
    assert first.status_code == 202 and again.status_code == 202
    assert [r["created"] for r in first.json()["runs"]] == [True, True]
    assert [r["created"] for r in again.json()["runs"]] == [False, False]
    assert [r["run_id"] for r in first.json()["runs"]] == [
        r["run_id"] for r in again.json()["runs"]
    ]
    with session_scope() as s:
        snapshots = s.scalars(
            select(RunSnapshot).join(
                PipelineRun, PipelineRun.snapshot_id == RunSnapshot.id
            )
        ).all()
    assert len(snapshots) == 2
    assert all(x.canonical["diagnostic"] == "raw_text_only" for x in snapshots)
    assert all(x.canonical["index_variant_key"] for x in snapshots)
    assert len(sent) == 2


def test_baseline_rejects_versions_outside_the_knowledge_base(client, env, sent):
    """A document version that is not in the KB, or an unknown KB, is a 404 and starts nothing."""
    body = {"document_version_ids": ["v0", "nope"], "config_version_id": env}
    assert client.post(API, json=body).status_code == 404
    assert client.post(API.replace("/kb/", "/other/"), json=body).status_code == 404
    assert sent == []
