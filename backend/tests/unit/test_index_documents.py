"""`build_document`: the Document a chunk becomes, with scalar metadata and stable ids."""

from datetime import UTC, datetime

from app.ingestion.index import build_document
from app.models import Chunk, SearchRepresentationRow

IDS = ("doc-1", "kb-1", 2)


def chunk(**over) -> Chunk:
    values = {
        "id": "c1", "run_id": "r", "document_version_id": "v", "ordinal": 0, "strategy": "title",
        "section_title": None, "section_path": ["A", "B"], "original_text": "orig text",
        "pages": [3, 4], "page_start": 3, "page_end": 4, "source_elements": [], "asset_refs": [],
        "table_html": None, "bboxes": [], "association": [], "content_hash": "h", "params": {},
        "modalities": ["text"], "summarization_required": False, "status": "classified",
        "created_at": datetime.now(UTC),
    }  # fmt: skip
    return Chunk(**{**values, **over})


def rep(text: str, kind: str = "original_text") -> SearchRepresentationRow:
    return SearchRepresentationRow(
        chunk_id="c1", representation_type=kind, status="completed", search_text=text
    )


def test_text_only_document_uses_original_text():
    """AC1: a text-only chunk is embedded as its original text, byte for byte."""
    doc = build_document(chunk(), rep("orig text"), IDS, None)
    assert doc["page_content"] == "orig text" == chunk().original_text
    assert doc["metadata"]["text_only"] is True


def test_prefixed_text_is_taken_as_is():
    """A title-prefixed search_text from T10 is not rewritten by this stage."""
    assert (
        build_document(chunk(), rep("A > B\n\norig text"), IDS, None)["page_content"]
        == "A > B\n\norig text"
    )


def test_multimodal_document_uses_ai_search_text():
    """AC1: a multimodal chunk is embedded as the AI search text, not its original text."""
    doc = build_document(
        chunk(modalities=["text", "image"], summarization_required=True),
        rep("a diagram of x", "ai_search_text"),
        IDS,
        "runs/r/a.png",
    )
    meta = doc["metadata"]
    assert doc["page_content"] == "a diagram of x"
    assert (meta["representation_type"], meta["text_only"], meta["has_image"]) == (
        "ai_search_text",
        False,
        True,
    )
    assert meta["original_artifact_ref"] == "runs/r/a.png"


def test_metadata_is_scalar_and_complete():
    """AC1: every contract key is present, values are scalars, and the id is the chunk id, stable."""
    doc = build_document(chunk(), rep("t"), IDS, None)
    meta = doc["metadata"]
    assert set(meta) == {
        "chunk_id", "document_id", "knowledge_base_id", "document_version", "section",
        "pages", "page_start", "page_end", "modalities", "has_image", "has_table",
        "has_formula", "text_only", "representation_type", "original_artifact_ref",
        "content_hash",
    }  # fmt: skip
    assert all(isinstance(v, (str, int, bool)) for v in meta.values())
    assert (meta["section"], meta["pages"], meta["original_artifact_ref"]) == (
        "A > B",
        "3,4",
        "chunk:c1",
    )
    assert doc["id"] == "c1" and doc == build_document(chunk(), rep("t"), IDS, None)


def test_pageless_chunk_omits_page_keys_and_empty_section():
    """A DOCX-like chunk has no page or section keys instead of None values."""
    meta = build_document(
        chunk(pages=[], page_start=None, page_end=None, section_path=[]),
        rep("t"),
        IDS,
        None,
    )["metadata"]
    assert not {"pages", "page_start", "page_end", "section"} & set(meta)
