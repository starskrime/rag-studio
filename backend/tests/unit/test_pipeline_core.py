"""Pipeline core on a temp SQLite file: the plan, event sequences and the claim rule."""

from datetime import UTC, datetime

import pytest

from app.db import get_engine, session_scope, write_with_retry
from app.events import append_event
from app.ingestion import pipeline
from app.models import (
    Base,
    Document,
    DocumentVersion,
    KnowledgeBase,
    PipelineEvent,
    PipelineRun,
    RunSnapshot,
)


@pytest.fixture
def db(sqlite_env):
    Base.metadata.create_all(get_engine())


def _run(run_id: str, status: str = "pending") -> None:
    now = datetime.now(UTC)
    with session_scope(write=True) as s:
        s.add(
            KnowledgeBase(
                id=f"kb{run_id}",
                name=run_id,
                name_key=run_id,
                created_at=now,
                updated_at=now,
            )
        )
        s.add(
            RunSnapshot(
                id=f"s{run_id}",
                kind="ingestion",
                canonical={},
                hash=run_id,
                created_at=now,
            )
        )
        s.flush()
        s.add(
            Document(
                id=f"d{run_id}", knowledge_base_id=f"kb{run_id}", filename="a.pdf", format="pdf",
                checksum=run_id, size_bytes=1, page_count=1, file_path="p", status="uploaded",
                created_at=now, updated_at=now,
            )
        )  # fmt: skip
        s.flush()
        s.add(
            DocumentVersion(
                id=f"v{run_id}",
                document_id=f"d{run_id}",
                version_number=1,
                status="uploaded",
                created_at=now,
            )
        )
        s.flush()
        s.add(
            PipelineRun(
                id=run_id, document_version_id=f"v{run_id}", snapshot_id=f"s{run_id}",
                status=status, idempotency_key=run_id, attempt=1, created_at=now,
            )
        )  # fmt: skip


def test_plan_is_upload_only_for_an_empty_registry():
    """No registered stage means the plan is just `upload`."""
    assert pipeline.plan() == ["upload"]


def test_plan_orders_and_filters_registered_stages(monkeypatch):
    """Registered stages join the plan in PIPELINE_ORDER, whatever the registry order."""
    monkeypatch.setitem(pipeline.STAGES, "embed", None)
    monkeypatch.setitem(pipeline.STAGES, "chunk", None)
    assert pipeline.plan() == ["upload", "chunk", "embed"]


def test_event_sequences_are_per_run_from_one(db):
    """Each run numbers its own events 1..n independently."""

    _run("a")
    _run("b")

    def append(s):
        return [
            append_event(s, PipelineEvent, "run_id", run, "stage.updated", {})
            for run in ("a", "a", "b", "a", "b")
        ]

    assert write_with_retry(append) == [1, 2, 1, 3, 2]


@pytest.mark.parametrize(
    ("status", "claimed"),
    [
        ("pending", True),
        ("retrying", True),
        ("running", False),
        ("completed", False),
        ("failed", False),
        ("cancelled", False),
    ],
)
def test_claim_accepts_only_pending_and_retrying_once(db, status, claimed):
    """Only pending and retrying runs can be claimed, and a second claim loses."""
    _run("r", status)
    assert (pipeline.claim_run("r") is not None) is claimed
    assert pipeline.claim_run("r") is None
