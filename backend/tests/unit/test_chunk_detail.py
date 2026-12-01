"""The pure blocks of GET /chunks/{id}: what a representation row and a stored vector show."""

import numpy as np
import pytest

from app.api.chunks import ai_block, embedding_block, search_block
from app.models import IndexRecord, IndexVariant, SearchRepresentationRow


def rep(**fields) -> SearchRepresentationRow:
    base = {
        "representation_type": "ai_search_text", "status": "completed",
        "skip_reason": None, "search_text": "found", "warnings": [], "model": "m",
        "prompt_version_id": "p1", "ai_input": None, "ai_output": None, "usage": None,
        "duration_ms": None, "cache_hit": False, "error": None,
    }  # fmt: skip
    return SearchRepresentationRow(**{**base, **fields})


def test_text_only_chunk_is_skipped_success_with_original_search_text():
    """A text-only chunk keeps its original text as search text and shows no AI input or output."""
    row = rep(
        status="skipped", skip_reason="text_only", representation_type="original_text"
    )
    search, ai = search_block(row), ai_block(row)
    assert search["skipped"] and search["skipped_reason"] == "text_only"
    assert search["search_text"] == "found" and search["status"] == "skipped"
    assert ai["status"] == "skipped" and ai["output"] is None
    assert ai["rendered_messages"] is None and ai["input_asset_ids"] == []


def test_multimodal_chunk_has_ai_block_with_rendered_messages_and_input_assets():
    """rendered_messages is the stored ai_input minus images; input_asset_ids come from the images."""
    row = rep(
        ai_input={
            "system": "s", "user": "u", "section_path": ["A"],
            "images": [{"artifact_id": "a1", "sha256": "x"}],
        },
        ai_output={"search_text": "found"}, usage={"total_tokens": 3}, duration_ms=12, cost=0.002, currency="USD",
    )  # fmt: skip
    ai = ai_block(row)
    assert ai["rendered_messages"] == {
        "system": "s",
        "user": "u",
        "section_path": ["A"],
    }
    assert ai["input_asset_ids"] == ["a1"] and ai["output"] == {"search_text": "found"}
    assert ai["usage"] == {"total_tokens": 3} and ai["duration_ms"] == 12
    assert ai["cost"] == 0.002 and ai["currency"] == "USD"


def test_failed_representation_carries_error_not_output():
    """A failed call shows its error and no output."""
    ai = ai_block(rep(status="failed", error={"code": "boom"}))
    assert ai["status"] == "failed" and ai["error"] == {"code": "boom"}
    assert ai["output"] is None


def test_search_status_skipped_is_not_error():
    """Skipped is a success status: no error on either block."""
    row = rep(status="skipped", skip_reason="text_only")
    assert ai_block(row)["error"] is None and search_block(row)["status"] == "skipped"


def test_no_representation_gives_null_blocks():
    """Before summarize ran there is neither a search block nor an AI block."""
    assert search_block(None) is None and ai_block(None) is None


def test_secret_in_rendered_messages_is_redacted():
    """An API key inside the stored prompt never leaves the server."""
    row = rep(ai_input={"system": "key sk-abc123_DEF", "user": "u", "images": []})
    assert ai_block(row)["rendered_messages"]["system"] == "key [REDACTED]"


def variant(**f) -> IndexVariant:
    return IndexVariant(
        **{"status": "ready", "embedding_model": "e", "embedding_dimensions": 20, **f}
    )


def record(**f) -> IndexRecord:
    vector = np.arange(20, dtype="<f4").tobytes()
    return IndexRecord(
        **{
            "status": "indexed", "vector": vector, "embedding_input_hash": "h",
            "token_estimate": 7, **f,
        }
    )  # fmt: skip


def test_embedding_preview_is_first_16_values_and_full_vector_only_on_request():
    """vector_preview has 16 floats, norm is real, and `vector` appears only with include_vector."""
    got = embedding_block(variant(), record(), include_vector=False)
    assert (
        got["vector_preview"] == [float(i) for i in range(16)] and "vector" not in got
    )
    assert got["estimated"] is True and got["dimensions"] == 20
    assert (
        got["norm"] == pytest.approx(np.linalg.norm(np.arange(20)))
        and got["token_estimate"] == 7
    )
    assert (
        len(embedding_block(variant(), record(), include_vector=True)["vector"]) == 20
    )


def test_embedding_unavailable_reasons():
    """No variant, a purged variant and an unindexed chunk each say why there is no vector."""

    def reason(*args):
        return embedding_block(*args, include_vector=False)["reason"]

    assert reason(None, record()) == "no_ready_variant"
    assert reason(variant(status="purged"), record()) == "variant_purged"
    assert (
        reason(variant(), record(status="skipped", vector=None)) == "chunk_not_indexed"
    )
    assert reason(variant(), None) == "chunk_not_indexed"
