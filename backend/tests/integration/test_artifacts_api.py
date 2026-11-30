"""GET /artifacts/{id}: bytes, headers, 404, 410 and no path built from the request."""

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.main import app
from app.models import Artifact
from tests.integration.test_partition_stage import (  # noqa: F401 (fixtures)
    child,
    pdf,
    run_stage,
)

API = "/api/v1"
pytestmark = pytest.mark.usefixtures("child")


@pytest.fixture
def served(env):
    """A client and the artifact rows of one real stage run."""
    run_id = run_stage(env)
    with session_scope() as s:
        rows = {
            r.kind: r
            for r in s.scalars(select(Artifact).where(Artifact.run_id == run_id))
        }
    return TestClient(app), rows


def test_crop_is_served_with_its_stored_sha256_and_safe_headers(served):
    """AC7: 200, the stored mime, nosniff, and bytes that hash to the row's sha256."""
    client, rows = served
    res = client.get(f"{API}/artifacts/{rows['formula_crop'].id}")
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/png"
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["etag"] == f'"{rows["formula_crop"].sha256}"'
    assert hashlib.sha256(res.content).hexdigest() == rows["formula_crop"].sha256


def test_json_artifact_is_served_as_application_json(served):
    """The enriched elements file is inspectable as JSON."""
    client, rows = served
    res = client.get(f"{API}/artifacts/{rows['elements_enriched'].id}")
    assert res.headers["content-type"] == "application/json"
    assert res.json()["schema_version"] == 1


def test_unknown_id_is_404_with_the_envelope(served):
    """AC7: an unknown id is artifact_not_found."""
    res = served[0].get(f"{API}/artifacts/nope")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "artifact_not_found"


def test_file_deleted_from_disk_is_410(served):
    """AC7: a row whose file is gone answers 410 artifact_unavailable."""
    client, rows = served
    (Path(get_settings().storage_root) / rows["image"].relative_path).unlink()
    res = client.get(f"{API}/artifacts/{rows['image'].id}")
    assert res.status_code == 410
    assert res.json()["error"]["code"] == "artifact_unavailable"


@pytest.mark.parametrize("bad", ["../x", "..%2F..%2Fetc%2Fpasswd", "%2e%2e/x"])
def test_dotdot_ids_never_reach_the_filesystem(served, bad):
    """AC7: a request containing ../ is refused before any file is read."""
    assert served[0].get(f"{API}/artifacts/{bad}").status_code == 404


def test_forged_relative_path_is_410_and_not_served(served):
    """AC7: a row with .. in its path is never opened, even when the target exists."""
    client, rows = served
    root = Path(get_settings().storage_root)
    (root.parent / "secret.png").write_bytes(b"secret")

    def forge(s):
        # Artifacts are immutable (no UPDATE), so swap in a forged copy of the row.
        row = s.get(Artifact, rows["image"].id)
        cols = {c.key: getattr(row, c.key) for c in Artifact.__table__.columns}
        s.delete(row)
        s.flush()
        s.add(Artifact(**{**cols, "relative_path": "../secret.png"}))

    write_with_retry(forge)
    res = client.get(f"{API}/artifacts/{rows['image'].id}")
    assert res.status_code == 410 and b"secret" not in res.content
