"""Artifact rows and files leave with their document or knowledge base, and sweep clears debris."""

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import storage
from app.db import session_scope
from app.ingestion import pipeline
from app.main import app
from app.models import Artifact, PipelineRun


def _doc(n: int) -> str:
    return str(uuid.UUID(int=n))


def _add_artifacts(env, root, n: int) -> str:
    """A run on version v<n> with two artifact rows and files at their final path."""
    run_id = pipeline.launch_run(
        document_version_id=f"v{n}", config_version_id=env, idempotency_key=f"k{n}"
    )[0].id
    rel = storage.artifact_dir_rel("kb", _doc(n), f"v{n}", run_id)
    (root / rel).mkdir(parents=True)
    with session_scope(write=True) as s:
        for name in ("elements.json", "el_1.png"):
            (root / rel / name).write_bytes(b"x")
            s.add(
                Artifact(
                    id=storage.artifact_id(run_id, "image", name, "s"),
                    run_id=run_id,
                    document_version_id=f"v{n}",
                    kind="image",
                    relative_path=f"{rel}/{name}",
                    mime="image/png",
                    sha256="s",
                    bytes=1,
                    provenance={},
                    created_at=datetime.now(UTC),
                )
            )
    return rel


def _rows(n: int) -> int:
    with session_scope() as s:
        return s.scalar(
            select(func.count())
            .select_from(Artifact)
            .where(Artifact.document_version_id == f"v{n}")
        )


@pytest.fixture
def client(env, sent):
    return TestClient(app)


def test_deleting_a_document_removes_its_artifact_rows_and_directory(
    env, client, storage_root
):
    """AC12: rows and files of the deleted document go; a sibling and a foreign file stay."""
    gone = _add_artifacts(env, storage_root, 1)
    kept = _add_artifacts(env, storage_root, 2)
    outside = storage_root / "documents" / "unrelated.txt"
    outside.parent.mkdir(parents=True, exist_ok=True)
    outside.write_bytes(b"keep")
    assert client.delete(f"/api/v1/documents/{_doc(1)}").status_code == 204
    assert _rows(1) == 0 and not (storage_root / gone).exists()
    assert not (storage_root / "artifacts/kb" / _doc(1)).exists()
    assert _rows(2) == 2 and (storage_root / kept / "el_1.png").is_file()
    assert outside.read_bytes() == b"keep"
    assert list((storage_root / "trash").iterdir()) == []


def test_deleting_a_knowledge_base_removes_every_artifact_and_the_kb_directory(
    env, client, storage_root
):
    """AC12: a KB delete clears all its documents' artifacts and the empty kb directory."""
    _add_artifacts(env, storage_root, 1)
    _add_artifacts(env, storage_root, 2)
    assert client.delete("/api/v1/knowledge-bases/kb").status_code == 204
    with session_scope() as s:
        assert s.scalar(select(func.count()).select_from(Artifact)) == 0
        assert s.scalar(select(func.count()).select_from(PipelineRun)) == 0
    assert not (storage_root / "artifacts/kb").exists()


def test_sweep_removes_orphan_artifact_and_run_directories_only(env, storage_root):
    """An artifact directory without a document and a runs directory without a run are removed."""
    kept = _add_artifacts(env, storage_root, 1)
    run_id = kept.split("/")[4]
    (storage_root / "runs" / run_id / "partition").mkdir(parents=True)
    (storage_root / "runs" / "no-such-run").mkdir(parents=True)
    (storage_root / "artifacts/kb/gone-doc/v/r/partition").mkdir(parents=True)
    storage.sweep()
    assert not (storage_root / "artifacts/kb/gone-doc").exists()
    assert not (storage_root / "runs/no-such-run").exists()
    assert (storage_root / kept / "el_1.png").is_file()
    assert (storage_root / "runs" / run_id).is_dir()


def test_sweep_restores_artifacts_staged_by_a_delete_that_died(env, storage_root):
    """A crash between staging and commit: the row exists, so sweep puts the directory back."""
    rel = _add_artifacts(env, storage_root, 1)
    (storage_root / "trash").mkdir(exist_ok=True)
    (storage_root / "artifacts/kb" / _doc(1)).rename(
        storage_root / "trash" / f"{_doc(1)}.artifacts"
    )
    storage.sweep()
    assert (storage_root / rel / "el_1.png").is_file()
    assert list((storage_root / "trash").iterdir()) == []
