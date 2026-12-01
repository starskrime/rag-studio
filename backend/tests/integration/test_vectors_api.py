"""Vector Explorer list and record routes over real Chroma and a migrated file DB; embeddings are the counting fake."""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, update

from app import vector_store
from app.db import session_scope
from app.main import app
from app.models import IndexVariant, KbChatSelection
from app.retrieval.projection import PROJECTION_LABEL
from tests.integration import test_prepare_embed_stages as prepared
from tests.integration.test_index_carry_forward import publish
from tests.integration.test_index_stages import FOUR, drop_collections, variants  # noqa: F401
from tests.integration.test_prepare_embed_stages import (
    seed_run,
    text_chunk,
    with_embedding,
)

embedder = prepared.embedder  # the counting fake embedder fixture
URL = "/api/v1/knowledge-bases/kb/vectors"
N = 25


@pytest.fixture
def api(env):
    return TestClient(app)


def paged(i: int) -> tuple[dict, dict]:
    """A text-only chunk on pages i%5+1 (spanning two pages when i%3 == 0); every fifth one is a table chunk."""
    chunk, rep = text_chunk(f"chunk number {i}")
    start = i % 5 + 1
    chunk.update(
        page_start=start, page_end=start + (i % 3 == 0), pages=[start],
        modalities=["text", "table"] if i % 5 == 0 else ["text"],
    )  # fmt: skip
    return chunk, rep


@pytest.fixture
def variant(env, embedder, monkeypatch):
    """A ready variant holding N records."""
    seed_run(env, [paged(i) for i in range(N)], monkeypatch, stages=FOUR)
    (v,) = variants()
    return v


def page_ids(api, url: str, limit: int = 5) -> list[str]:
    ids, offset = [], 0
    while True:
        body = api.get(f"{url}?limit={limit}&offset={offset}").json()
        ids += [i["id"] for i in body["items"]]
        if not body["has_more"]:
            return ids
        offset += limit


def test_list_returns_items_with_dimensions_and_total(api, variant):
    """AC1: items carry id == chunk_id and the variant's dimensions; the header has collection, count and configuration."""
    body = api.get(f"{URL}?variant_id={variant.id}&limit=10").json()
    assert len(body["items"]) == 10 and body["total"] == N and body["has_more"] is True
    item = body["items"][0]
    assert item["id"] == item["chunk_id"] == item["metadata"]["chunk_id"]
    assert item["dimensions"] == variant.embedding_dimensions
    assert item["chunk_url"] == f"/chunks/{item['id']}" and "vector" not in item
    head = body["variant"]
    assert (
        head["collection_name"] == variant.collection_name and head["record_count"] == N
    )
    assert head["configuration"]["hnsw"]["space"] == "cosine"


def test_list_paginates_without_duplicates_and_is_repeatable(api, variant):
    """Characterization (design 2.3): get(limit, offset) returns a stable order, so pages never repeat or skip a record."""
    first, second = page_ids(api, URL), page_ids(api, URL)
    assert first == second and len(set(first)) == len(first) == N
    last = api.get(f"{URL}?limit=5&offset=20").json()
    assert len(last["items"]) == 5 and last["has_more"] is False


def test_list_modality_and_page_filters(api, variant):
    """AC2: a modality filter returns only that modality, a page filter only records spanning the page, total is null."""
    table = api.get(f"{URL}?modality=table&limit=50").json()
    assert len(table["items"]) == 5 and table["total"] is None
    assert all(i["metadata"]["has_table"] is True for i in table["items"])
    page3 = api.get(f"{URL}?page=3&limit=50").json()["items"]
    assert page3 and all(
        i["metadata"]["page_start"] <= 3 <= i["metadata"]["page_end"] for i in page3
    )
    assert len(page3) < N


def test_where_and_bool_and_range_against_real_chroma(variant):
    """Characterization (design 2.3): $and with bool equality and $lte/$gte ranges is accepted by Chroma 1.5.9."""
    collection = vector_store.chroma_client().get_collection(variant.collection_name)
    where = {
        "$and": [
            {"knowledge_base_id": "kb"},
            {"index_variant_id": variant.id},
            {"has_table": True},
            {"page_start": {"$lte": 2}},
            {"page_end": {"$gte": 2}},
        ]
    }
    got = collection.get(where=where, limit=50, include=["metadatas"])
    assert got["ids"] and all(
        m["has_table"] and m["page_start"] <= 2 <= m["page_end"]
        for m in got["metadatas"]
    )


def test_list_query_rejects_raw_where_collection_and_over_ceiling(api, variant):
    """AC6: where and collection_name are 422 and a limit above the ceiling is 422, never clamped."""
    for query in ("where=%7B%7D", "collection_name=x", "limit=201", "limit=0"):
        assert api.get(f"{URL}?{query}").status_code == 422


def test_poisoned_record_never_listed(api, variant):
    """A record of another KB or another variant inside the same collection is absent from list and record routes."""
    collection = vector_store.chroma_client().get_collection(variant.collection_name)
    dims = variant.embedding_dimensions
    collection.add(
        ids=["poison-kb", "poison-variant"],
        embeddings=[[1.0] * dims] * 2,
        documents=["a", "b"],
        metadatas=[
            {"knowledge_base_id": "other", "index_variant_id": variant.id},
            {"knowledge_base_id": "kb", "index_variant_id": "elsewhere"},
        ],
    )
    assert collection.count() == N + 2
    ids = page_ids(api, URL, limit=50)
    assert len(ids) == N and not {"poison-kb", "poison-variant"} & set(ids)
    assert api.get(f"{URL}/poison-kb").status_code == 404
    assert api.get(f"{URL}/poison-variant").status_code == 404


def test_two_variants_with_different_dimensions_stay_isolated(
    api, env, embedder, monkeypatch
):
    """Each variant lists only its own records at its own dimensions."""
    publish(env, monkeypatch, 0)
    embedder.dim = 64
    publish(env, monkeypatch, 1, config=with_embedding(env, dimensions=64))
    a, b = variants()
    assert (a.embedding_dimensions, b.embedding_dimensions) == (1536, 64)
    for v in (a, b):
        body = api.get(f"{URL}?variant_id={v.id}").json()
        assert (
            len(body["items"]) == 3
            and body["variant"]["dimensions"] == v.embedding_dimensions
        )
        assert {i["dimensions"] for i in body["items"]} == {v.embedding_dimensions}
        record = api.get(f"{URL}/{body['items'][0]['id']}?variant_id={v.id}").json()
        assert len(record["vector"]) == v.embedding_dimensions


def test_variant_of_other_kb_is_404_and_purged_is_410(api, variant, add_variant):
    """AC3: another KB's variant or an unknown one is variant_not_found, a purged one variant_purged, an unknown KB 404."""
    other = add_variant("iv-other", kb_id="kb2")
    for variant_id in (other, "nope"):
        r = api.get(f"{URL}?variant_id={variant_id}")
        assert r.status_code == 404 and r.json()["error"]["code"] == "variant_not_found"
        assert api.get(f"{URL}/x?variant_id={variant_id}").status_code == 404
    assert api.get("/api/v1/knowledge-bases/nope/vectors").status_code == 404
    with session_scope(write=True) as s:
        s.execute(
            update(IndexVariant)
            .where(IndexVariant.id == variant.id)
            .values(status="purged")
        )
    r = api.get(f"{URL}?variant_id={variant.id}")
    assert r.status_code == 410 and r.json()["error"]["code"] == "variant_purged"


def test_default_variant_is_chat_selected_then_latest_ready(
    api, env, embedder, monkeypatch
):
    """Without variant_id the list uses the chat selection, else the newest ready variant, else an empty page."""
    assert api.get(URL).json()["variant"] is None
    publish(env, monkeypatch, 0)
    publish(env, monkeypatch, 1)
    a, b = variants()
    assert api.get(URL).json()["variant"]["id"] == b.id
    with session_scope(write=True) as s:
        s.execute(update(KbChatSelection).values(index_variant_id=a.id))
    assert api.get(URL).json()["variant"]["id"] == a.id
    with session_scope(write=True) as s:
        s.execute(delete(KbChatSelection))
    assert api.get(URL).json()["variant"]["id"] == b.id


def test_record_has_vector_norm_and_lineage(api, variant):
    """AC4: the record has the full vector, its norm, persisted lineage and the chunk link; unknown ids are 404."""
    first = api.get(URL).json()["items"][0]
    r = api.get(f"{URL}/{first['id']}?variant_id={variant.id}").json()
    assert len(r["vector"]) == variant.embedding_dimensions == r["dimensions"]
    assert r["vector_norm"] == pytest.approx(sum(x * x for x in r["vector"]) ** 0.5)
    assert (
        r["chunk_url"] == f"/chunks/{first['id']}"
        and r["document"] == first["document"]
    )
    lineage = r["lineage"]
    assert lineage["index_variant_id"] == variant.id
    assert lineage["embedding_model"] == variant.embedding_model
    assert lineage["representation_type"] == "original_text"
    assert lineage["search_text_prompt_version_id"] is None
    assert lineage["chunk_strategy"] == "title" and lineage["chunk_params"] == {}
    assert (
        lineage["ingestion_snapshot_id"]
        and lineage["run_id"]
        and lineage["document_id"]
    )
    assert api.get(f"{URL}/nope").status_code == 404


def test_data_survives_a_new_chroma_client(api, variant):
    """Restart persistence: a fresh Chroma client reads the same records."""
    before = page_ids(api, URL, limit=50)
    vector_store.chroma_client.cache_clear()
    assert page_ids(api, URL, limit=50) == before


def test_chroma_down_returns_503_envelope(api, variant, monkeypatch):
    """An unreachable Chroma is the vector_store_unavailable envelope with a correlation id."""

    def down():
        raise httpx.ConnectError("chroma down")

    monkeypatch.setattr(vector_store, "chroma_client", down)
    r = api.get(URL)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "vector_store_unavailable"
    assert r.json()["error"]["correlation_id"]


def test_projection_returns_points_label_and_repeats(api, variant):
    """AC8: at most `limit` 2D points with ratios and the literal label, truncated when cut, identical on a repeat call."""
    url = f"{URL}/projection?variant_id={variant.id}"
    body = api.get(f"{url}&limit=10").json()
    assert body["method"] == "pca" and body["components"] == 2
    assert body["label"] == PROJECTION_LABEL
    assert body["n_points"] == len(body["points"]) == 10 and body["truncated"] is True
    assert len(body["explained_variance_ratio"]) == 2
    point = body["points"][0]
    assert point["id"] == point["chunk_id"] and point["modality"] in {
        "text_only",
        "table",
    }
    assert point["document_id"] and {"x", "y"} <= point.keys()
    assert api.get(f"{url}&limit=10").json() == body
    whole = api.get(url).json()
    assert whole["n_points"] == N and whole["truncated"] is False
    assert {p["modality"] for p in whole["points"]} == {"text_only", "table"}


def test_projection_two_records_is_422(api, variant):
    """Fewer than three records is insufficient_points, not an empty plot."""
    collection = vector_store.chroma_client().get_collection(variant.collection_name)
    collection.delete(ids=collection.get()["ids"][2:])
    r = api.get(f"{URL}/projection")
    assert r.status_code == 422 and r.json()["error"]["code"] == "insufficient_points"


def test_projection_route_does_not_collide_with_record_id(api, variant):
    """/vectors/projection is the projection and /vectors/<id> the record, in that order."""
    assert "points" in api.get(f"{URL}/projection").json()
    first = api.get(URL).json()["items"][0]["id"]
    assert api.get(f"{URL}/{first}").json()["id"] == first


def test_projection_other_kb_is_404_and_limit_above_ceiling_is_422(
    api, variant, add_variant
):
    """Another KB's variant is variant_not_found; a limit above PROJECTION_MAX_POINTS is a 422, never clamped."""
    other = add_variant("iv-other", kb_id="kb2")
    assert api.get(f"{URL}/projection?variant_id={other}").status_code == 404
    assert api.get(f"{URL}/projection?limit=2001").status_code == 422
    assert api.get(f"{URL}/projection?limit=0").status_code == 422
