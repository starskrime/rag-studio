"""GET /chunks/{id} over a published variant: real SQLite and Chroma, fake embedder, no AI call."""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app import vector_store
from app.config import get_settings
from app.db import session_scope
from app.main import app
from app.models import (
    Artifact,
    Chunk,
    IndexVariant,
    KnowledgeBase,
    SearchRepresentationRow,
)
from tests.integration import test_prepare_embed_stages as prepared
from tests.integration.test_index_carry_forward import publish
from tests.integration.test_index_stages import drop_collections, variants  # noqa: F401
from tests.integration.test_index_variants_api import set_status

embedder = prepared.embedder  # the counting fake embedder fixture
URL = "/api/v1/chunks/{}"
KEYS = {
    "chunk_id", "document_id", "document_version_id", "knowledge_base_id", "run_id",
    "section_path", "pages", "modalities", "original", "search", "ai",
    "langchain_document", "embedding", "chroma", "provenance",
}  # fmt: skip
ELEMENTS = {
    "schema_version": 1,
    "pages": [{"page_number": 1, "width_pts": 600.0, "height_pts": 800.0, "rotation": 0}],
    "elements": [
        {
            "element_id": "e1", "order": 0, "category": "Table", "page_number": 1,
            "parent_id": None, "bbox_pts": [60, 80, 300, 400], "text": "t",
        }
    ],
}  # fmt: skip


def write_artifact(run_id, version, **fields) -> None:
    row = {
        "run_id": run_id, "document_version_id": version, "mime": "application/json",
        "sha256": "s", "bytes": 1, "provenance": {}, "created_at": datetime.now(UTC),
        **fields,
    }  # fmt: skip
    with session_scope(write=True) as s:
        s.add(Artifact(**row))


@pytest.fixture
def api(env, embedder, monkeypatch):
    """A client and a published variant of run 0: chunk 0 is a table chunk with an AI representation, the rest are text-only."""
    run_id = publish(env, monkeypatch, 0)
    rel = f"runs/{run_id}/elements_enriched.json"
    path = Path(get_settings().storage_root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ELEMENTS))
    write_artifact(
        run_id, "v0", id=f"{run_id}-el", kind="elements_enriched", relative_path=rel
    )
    write_artifact(run_id, "v0", id=f"{run_id}-img", kind="table_image", relative_path=f"{rel}.png", mime="image/png")  # fmt: skip
    with session_scope(write=True) as s:
        table, text = s.scalars(
            select(Chunk).where(Chunk.run_id == run_id).order_by(Chunk.ordinal)
        ).all()[:2]
        table.modalities, table.table_html = ["text", "table"], "<table/>"
        table.source_elements = [{"element_id": "e1"}]
        table.association = [{"method": "own"}]
        table.asset_refs = [
            {"artifact_id": f"{run_id}-img", "kind": "table_image", "element_id": "e1"}
        ]
        s.execute(
            update(SearchRepresentationRow)
            .where(SearchRepresentationRow.chunk_id == table.id)
            .values(
                status="completed", skip_reason=None, representation_type="ai_search_text",
                model="m", ai_input={
                    "system": "s", "user": "u", "section_path": ["Doc"],
                    "images": [{"artifact_id": f"{run_id}-img"}],
                },
                ai_output={"search_text": "a table"}, usage={"total_tokens": 5},
            )
        )  # fmt: skip
        ids = (table.id, text.id)
    client = TestClient(app)
    client.table_id, client.text_id, client.run_id = *ids, run_id
    return client


def test_chunk_detail_shape_text_only(api):
    """A text-only chunk has exactly the contract keys, a skipped search block and a 16-value estimated embedding."""
    body = api.get(URL.format(api.text_id)).json()
    assert set(body) == KEYS and body["search"]["skipped_reason"] == "text_only"
    assert body["ai"]["status"] == "skipped" and body["ai"]["output"] is None
    emb = body["embedding"]
    assert (
        len(emb["vector_preview"]) == 16
        and emb["estimated"] is True
        and "vector" not in emb
    )
    (variant,) = variants()
    assert emb["dimensions"] == variant.embedding_dimensions
    assert body["chroma"]["collection_name"] == variant.collection_name
    assert body["chroma"]["id"] == api.text_id
    assert body["langchain_document"]["id"] == api.text_id
    assert body["provenance"]["run_id"] == api.run_id


def test_chunk_detail_multimodal_ai_block(api):
    """A table chunk shows rendered messages, input assets, original assets with a page fraction box, and provenance elements."""
    body = api.get(URL.format(api.table_id)).json()
    assert body["ai"]["rendered_messages"] == {
        "system": "s",
        "user": "u",
        "section_path": ["Doc"],
    }
    assert body["ai"]["input_asset_ids"] == [f"{api.run_id}-img"]
    asset = body["original"]["assets"][0]
    assert asset["bbox_frac"] == [0.1, 0.1, 0.5, 0.5] and asset["page"] == 1
    assert asset["url"] == f"/api/v1/artifacts/{api.run_id}-img"
    source = body["provenance"]["source_elements"][0]
    assert source["element_id"] == "e1" and source["bbox_frac"] == asset["bbox_frac"]
    assert body["provenance"]["association_method"] == "own"


def test_unknown_chunk_is_404(api):
    """A well-formed id with no chunk is chunk_not_found."""
    res = api.get(URL.format(uuid.uuid4()))
    assert res.status_code == 404 and res.json()["error"]["code"] == "chunk_not_found"


def test_malformed_uuid_is_422(api):
    """A chunk id that is not a UUID is a validation error."""
    assert api.get(URL.format("nope")).status_code == 422


def test_cross_kb_variant_id_is_404(api):
    """A variant of another knowledge base is refused."""
    (variant,) = variants()
    now = datetime.now(UTC)
    with session_scope(write=True) as s:
        s.add(
            KnowledgeBase(
                id="kb2", name="n2", name_key="n2", created_at=now, updated_at=now
            )
        )
        s.flush()
        s.execute(update(IndexVariant).where(IndexVariant.id == variant.id).values(knowledge_base_id="kb2"))  # fmt: skip
    res = api.get(URL.format(api.text_id), params={"variant_id": variant.id})
    assert res.status_code == 404 and res.json()["error"]["code"] == "variant_not_found"


def test_purged_variant_gives_unavailable_embedding_and_chroma(api):
    """A purged variant is named explicitly and both sections say variant_purged, still 200."""
    (variant,) = variants()
    set_status(variant.id, "purged")
    res = api.get(URL.format(api.text_id), params={"variant_id": variant.id})
    body = res.json()
    assert res.status_code == 200
    assert body["embedding"] == {"available": False, "reason": "variant_purged"}
    assert body["chroma"] == {"available": False, "reason": "variant_purged"}


def test_no_variant_gives_unavailable_sections(api):
    """Without a ready variant for the run, embedding and chroma say no_ready_variant."""
    (variant,) = variants()
    set_status(variant.id, "failed")
    body = api.get(URL.format(api.text_id)).json()
    for section in ("embedding", "chroma"):
        assert body[section] == {"available": False, "reason": "no_ready_variant"}
    assert body["search"] is not None and body["langchain_document"] is not None


def test_missing_chroma_record_degrades_chroma_only(api):
    """A record absent from the collection empties only the chroma section."""
    (variant,) = variants()
    vector_store.chroma_client().get_collection(variant.collection_name).delete(
        ids=[api.text_id]
    )
    body = api.get(URL.format(api.text_id)).json()
    assert body["chroma"] == {"available": False, "reason": "record_missing"}
    assert body["embedding"]["dimensions"] == variant.embedding_dimensions


def test_chroma_down_degrades_only_chroma_section(api, monkeypatch):
    """AC10: an unreachable Chroma leaves the response 200 with every other section populated."""

    def down():
        raise httpx.ConnectError("chroma is down")

    monkeypatch.setattr(vector_store, "chroma_client", down)
    res = api.get(URL.format(api.text_id))
    body = res.json()
    assert res.status_code == 200
    assert body["chroma"] == {"available": False, "reason": "chroma_unreachable"}
    assert body["embedding"]["vector_preview"] and body["search"] and body["original"]


def test_include_vector_returns_full_vector_only_on_flag(api):
    """The full vector has the variant's dimensions and appears only with include_vector=true."""
    (variant,) = variants()
    plain = api.get(URL.format(api.text_id)).json()["embedding"]
    full = api.get(URL.format(api.text_id), params={"include_vector": "true"}).json()
    assert "vector" not in plain
    assert len(full["embedding"]["vector"]) == variant.embedding_dimensions
