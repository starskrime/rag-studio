"""Index variant routes over real Chroma and a migrated file DB; embeddings are the counting fake."""

import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app import vector_store
from app.db import session_scope
from app.main import app
from app.models import IndexVariant
from tests.integration import test_prepare_embed_stages as prepared
from tests.integration.test_index_carry_forward import publish, selection
from tests.integration.test_index_stages import drop_collections, variants  # noqa: F401

embedder = prepared.embedder  # the counting fake embedder fixture
URL = "/api/v1"
KEYS = {
    "id", "revision", "status", "diagnostic", "embedding_model", "embedding_dimensions",
    "distance_metric", "record_count", "usage", "created_at", "published_at", "is_chat_selected",
}  # fmt: skip


@pytest.fixture
def api(env):
    return TestClient(app)


def set_status(variant_id: str, status: str) -> None:
    with session_scope(write=True) as s:
        s.execute(
            update(IndexVariant)
            .where(IndexVariant.id == variant_id)
            .values(status=status)
        )


def test_list_shape_filter_and_pagination(api, env, embedder, monkeypatch):
    """The list is newest first with the documented item keys, filters by status, caps limit at 200, and 404s an unknown KB."""
    publish(env, monkeypatch, 0)
    publish(env, monkeypatch, 1)
    a, b = variants()
    body = api.get(f"{URL}/knowledge-bases/kb/index-variants").json()
    assert [i["id"] for i in body["items"]] == [b.id, a.id] and body["total"] == 2
    item = body["items"][0]
    assert set(item) == KEYS and item["record_count"] == 6
    assert item["usage"]["estimated"] is True
    assert [i["is_chat_selected"] for i in body["items"]] == [True, False]
    set_status(a.id, "failed")
    ready = api.get(f"{URL}/knowledge-bases/kb/index-variants?status=ready").json()
    assert [i["id"] for i in ready["items"]] == [b.id]
    page = api.get(f"{URL}/knowledge-bases/kb/index-variants?limit=1&offset=1").json()
    assert [i["id"] for i in page["items"]] == [a.id] and page["total"] == 2
    assert (
        api.get(f"{URL}/knowledge-bases/kb/index-variants?limit=201").status_code == 422
    )
    assert (
        api.get(f"{URL}/knowledge-bases/kb/index-variants?status=x").status_code == 422
    )
    assert api.get(f"{URL}/knowledge-bases/nope/index-variants").status_code == 404


def test_detail_shape_and_live_chroma_count(api, env, embedder, monkeypatch):
    """AC13: the detail reports Chroma's own count and configuration; purged or collection-less variants show nulls without a 500."""
    publish(env, monkeypatch, 0)
    publish(env, monkeypatch, 1)
    a, b = variants()
    d = api.get(f"{URL}/index-variants/{b.id}").json()
    assert (
        d["chroma_count"] == d["record_count"] == 6 and d["knowledge_base_id"] == "kb"
    )
    assert d["configuration"]["hnsw"]["space"] == "cosine"
    assert d["references"] == {
        "chat_selection": True,
        "derived_variants": 0,
        "conversations": 0,
        "experiments": 0,
    }
    assert [m["document_version_id"] for m in d["source_manifest"]] == ["v0", "v1"]
    assert {"collection_name", "validation_report", "source_manifest_hash"} <= set(d)
    vector_store.chroma_client().delete_collection(a.collection_name)
    gone = api.get(f"{URL}/index-variants/{a.id}")
    assert gone.status_code == 200 and gone.json()["chroma_count"] is None
    set_status(b.id, "purged")
    purged = api.get(f"{URL}/index-variants/{b.id}").json()
    assert purged["chroma_count"] is None and purged["configuration"] is None
    assert api.get(f"{URL}/index-variants/nope").status_code == 404


def test_chat_variant_404_409_409_leaves_selection(
    api, env, embedder, monkeypatch, add_variant
):
    """AC9: another KB's, building and purged variants are refused and the selection stays; a ready one is selected by the user and later publishes keep it."""
    publish(env, monkeypatch, 0)
    publish(env, monkeypatch, 1)
    a, _ = variants()
    add_variant("other", kb_id="kb2")
    url = f"{URL}/knowledge-bases/kb/chat-variant"
    before = selection()
    assert api.put(url, json={"index_variant_id": "other"}).status_code == 404
    for status, code in (
        ("building", "variant_not_ready"),
        ("purged", "variant_not_ready"),
    ):
        set_status(a.id, status)
        r = api.put(url, json={"index_variant_id": a.id})
        assert (r.status_code, r.json()["error"]["code"]) == (409, code)
        assert selection() == before
    set_status(a.id, "ready")
    r = api.put(url, json={"index_variant_id": a.id})
    assert (r.status_code, r.json()) == (
        200,
        {"index_variant_id": a.id, "selected_by": "user"},
    )
    publish(env, monkeypatch, 2)
    assert selection() == (a.id, "user")


def test_chat_variant_rejects_diagnostic_409(api, env, embedder, monkeypatch):
    """AC18: a diagnostic variant cannot be selected for chat."""
    publish(env, monkeypatch, 0)
    (a,) = variants()
    with session_scope(write=True) as s:
        s.execute(update(IndexVariant).values(diagnostic=True))
    r = api.put(
        f"{URL}/knowledge-bases/kb/chat-variant", json={"index_variant_id": a.id}
    )
    assert (r.status_code, r.json()["error"]["code"]) == (409, "diagnostic_variant")


def test_purge_422_then_200(api, env, embedder, monkeypatch):
    """AC11: a missing acknowledgement or wrong name is 422; the right call returns the purged detail and drops the collection."""
    publish(env, monkeypatch, 0)
    (a,) = variants()
    url = f"{URL}/index-variants/{a.id}/purge"
    r = api.post(url, json={"confirm_collection_name": a.collection_name})
    assert (r.status_code, r.json()["error"]["code"]) == (
        422,
        "acknowledgement_required",
    )
    r = api.post(
        url,
        json={"acknowledge_reproducibility_loss": True, "confirm_collection_name": "x"},
    )
    assert (r.status_code, r.json()["error"]["code"]) == (422, "name_mismatch")
    r = api.post(
        url,
        json={
            "acknowledge_reproducibility_loss": True,
            "confirm_collection_name": a.collection_name,
        },
    )
    assert (
        r.status_code == 200
        and r.json()["status"] == "purged"
        and r.json()["chroma_count"] is None
    )
    assert selection() is None


def test_vector_store_down_is_503(api, env, embedder, monkeypatch):
    """A Chroma transport error becomes a 503 vector_store_unavailable in the standard envelope with the correlation id."""
    publish(env, monkeypatch, 0)
    (a,) = variants()

    def refuse():
        raise httpx.ConnectError("down")

    monkeypatch.setattr(vector_store, "chroma_client", refuse)
    r = api.get(f"{URL}/index-variants/{a.id}", headers={"X-Correlation-ID": "cid-1"})
    error = r.json()["error"]
    assert (r.status_code, error["code"], error["correlation_id"]) == (
        503,
        "vector_store_unavailable",
        "cid-1",
    )


def test_retrieval_snapshot_requires_existing_variant(api, env, add_variant):
    """A retrieval snapshot preview needs an existing variant (404 index_variant_not_found otherwise)."""
    body = {"kind": "retrieval", "config_version_id": env}
    r = api.post(
        f"{URL}/snapshots/preview", json={**body, "index_variant_id": "missing"}
    )
    assert (r.status_code, r.json()["error"]["code"]) == (
        404,
        "index_variant_not_found",
    )
    add_variant("iv1")
    assert (
        api.post(
            f"{URL}/snapshots/preview", json={**body, "index_variant_id": "iv1"}
        ).status_code
        == 200
    )


def test_references_count_experiments_using_the_variant(
    api, env, embedder, monkeypatch, sqlite_env
):
    """references.experiments counts the distinct experiments that hold a variant row for the index variant."""
    publish(env, monkeypatch, 0)
    (a,) = variants()
    assert vector_store.variant_references(a.id)["experiments"] == 0
    conn = sqlite3.connect(
        sqlite_env, isolation_level=None
    )  # foreign keys off: only the reference matters
    conn.execute(
        "INSERT INTO experiments (id, name, dataset_version_id, manifest, manifest_hash, source_manifest_hash, "
        "status, repetitions, case_concurrency, include_followups, max_llm_calls, cancel_requested, created_at) "
        "VALUES ('e1', 'n', 'dv', '{}', 'h', 's', 'draft', 1, 2, 0, 500, 0, 'now')"
    )
    for i in (0, 1):
        conn.execute(
            "INSERT INTO experiment_variants (id, experiment_id, label, position, index_variant_id, "
            f"retrieval_snapshot_id, generation_snapshot_id, judge_snapshot_id, factors) VALUES ('v{i}', 'e1', 'l{i}', {i}, "
            f"'{a.id}', 'r{i}', 'g', 'j', '{{}}')"
        )
    conn.close()
    assert vector_store.variant_references(a.id)["experiments"] == 1
