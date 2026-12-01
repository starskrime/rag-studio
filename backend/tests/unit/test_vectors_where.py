"""The explorer's where builder and metric strings: every Chroma filter is built here from typed fields only."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.db import get_engine, session_scope
from app.models import Base, Document, DocumentVersion, KnowledgeBase
from app.retrieval.search import VectorFilters, metric_semantics, typed_where


@pytest.fixture
def session(sqlite_env):
    Base.metadata.create_all(get_engine())
    now = datetime.now(UTC)
    with session_scope(write=True) as s:
        s.add(
            KnowledgeBase(
                id="kb", name="n", name_key="n", created_at=now, updated_at=now
            )
        )
        s.flush()
        for d in ("d1", "d2"):
            s.add(
                Document(
                    id=d, knowledge_base_id="kb", filename=f"{d}.pdf", format="pdf", checksum=d,
                    size_bytes=1, page_count=1, file_path="p", status="uploaded",
                    created_at=now, updated_at=now,
                )
            )  # fmt: skip
        s.flush()
        s.add(
            DocumentVersion(
                id="v1",
                document_id="d1",
                version_number=2,
                status="uploaded",
                created_at=now,
            )
        )
    with session_scope() as s:
        yield s


def where(session, **filters) -> list[dict]:
    return typed_where(session, "kb", "var", VectorFilters(**filters))["$and"]


ALL = {
    "modality": "table", "document_id": "d1", "document_version_id": "v1", "page": 3,
    "representation_type": "original_text",
}  # fmt: skip


@pytest.mark.parametrize("filters", [{}, {"modality": "image"}, {"page": 1}, ALL])
def test_where_always_has_kb_and_variant(session, filters):
    """Cross-KB isolation: the first two clauses are the KB and variant ids for every filter combination."""
    assert where(session, **filters)[:2] == [
        {"knowledge_base_id": "kb"},
        {"index_variant_id": "var"},
    ]


@pytest.mark.parametrize(
    ("filters", "clauses"),
    [
        ({"modality": "text_only"}, [{"text_only": True}]),
        ({"modality": "image"}, [{"has_image": True}]),
        ({"modality": "table"}, [{"has_table": True}]),
        ({"modality": "formula"}, [{"has_formula": True}]),
        ({"document_id": "d1"}, [{"document_id": "d1"}]),
        ({"representation_type": "ai_search_text"}, [{"representation_type": "ai_search_text"}]),
        ({"page": 3}, [{"page_start": {"$lte": 3}}, {"page_end": {"$gte": 3}}]),
    ],
)  # fmt: skip
def test_where_maps_each_typed_filter(session, filters, clauses):
    """Each typed filter becomes its documented metadata clause and nothing else."""
    assert where(session, **filters)[2:] == clauses


def test_where_resolves_document_version_id_to_number(session):
    """A version id becomes document_id plus the version number; unknown or foreign ids match nothing."""
    assert where(session, document_version_id="v1")[2:] == [
        {"document_id": "d1"},
        {"document_version": 2},
    ]
    nothing = [{"document_id": ""}]
    assert where(session, document_version_id="missing")[2:] == nothing
    assert where(session, document_version_id="v1", document_id="d2")[2:] == nothing


def test_metric_semantics_per_space():
    """Each space has its own distance sentence and none claims a normalized score."""
    assert "1 - cosine similarity" in metric_semantics("cosine")
    assert "inner product" in metric_semantics("ip")
    assert "squared Euclidean" in metric_semantics("l2")
    for space in ("cosine", "ip", "l2"):
        text = metric_semantics(space).lower()
        assert "normalized" not in text and "score" not in text


def test_list_query_rejects_where_and_collection_name():
    """The filter model forbids extras, so a raw where or collection name is a validation error."""
    for extra in ({"where": "{}"}, {"collection_name": "x"}):
        with pytest.raises(ValidationError):
            VectorFilters(**extra)
