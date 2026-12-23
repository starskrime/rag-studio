"""PipelineConfig schema, field metadata and the pure helpers (overlay, compare, variant key, cost)."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.canonical import canonical_hash
from app.pipeline_config import (
    PipelineConfig,
    compare_configs,
    estimate_cost,
    field_meta,
    flatten,
    index_variant_key,
    overlay,
    static_catalog,
)

SELECTORS = {
    "summarization": {"prompt_version_id": "v1"},
    "retrieval": {"rewrite_prompt_version_id": "v2"},
    "generation": {"prompt_version_id": "v3"},
    "evaluation": {"prompt_version_id": "v4"},
}


def build(**groups: dict) -> PipelineConfig:
    return PipelineConfig.model_validate(overlay(SELECTORS, groups))


def effective(**groups: dict) -> dict:
    return build(**groups).model_dump(mode="json")


def test_title_defaults_match_spec() -> None:
    """The default chunker is title-based 4000/3000/0, multipage, no overlap (spec 16)."""
    c = build().chunking
    assert (c.strategy, c.max_characters, c.new_after_n_chars) == ("title", 4000, 3000)
    assert (c.combine_text_under_n_chars, c.multipage_sections, c.overlap) == (
        0,
        True,
        0,
    )


def test_default_output_limits_leave_room_for_reasoning() -> None:
    """Reasoning tokens count toward the limit: 1024 truncated 5 of 12 summaries of the sample paper."""
    c = build()
    assert c.summarization.max_output_tokens == 4096
    assert c.retrieval.rewrite_max_output_tokens == 4096
    assert c.generation.max_output_tokens == 4096


def test_unknown_key_rejected() -> None:
    """A misspelt or unknown setting is an error, never silently dropped."""
    with pytest.raises(ValidationError):
        build(retrieval={"top_kk": 3})


def test_overlap_not_below_size_rejected() -> None:
    """Title overlap must stay below max_characters."""
    with pytest.raises(ValidationError, match="overlap"):
        build(chunking={"strategy": "title", "overlap": 4000})


def test_new_after_above_max_rejected() -> None:
    """The soft limit cannot exceed the hard limit."""
    with pytest.raises(ValidationError, match="new_after_n_chars"):
        build(chunking={"strategy": "title", "new_after_n_chars": 5000})


def test_recursive_overlap_rule() -> None:
    """Recursive chunk_overlap must stay below chunk_size."""
    with pytest.raises(ValidationError, match="chunk_overlap"):
        build(
            chunking={"strategy": "recursive", "chunk_size": 100, "chunk_overlap": 100}
        )


def test_extraction_field_rejected_unless_hi_res() -> None:
    """A non-default hi_res-only field under another strategy is rejected, not ignored."""
    with pytest.raises(ValidationError, match="hi_res"):
        build(partition={"strategy": "fast", "infer_table_structure": False})
    assert build(partition={"strategy": "fast"}).partition.strategy == "fast"


def test_hash_independent_of_key_order() -> None:
    """The same settings given in another key order hash identically after validation."""
    a = effective(retrieval={"top_k": 3, "history_turns": 2})
    b = effective(retrieval={"history_turns": 2, "top_k": 3})
    assert canonical_hash(a) == canonical_hash(dict(reversed(b.items())))


def test_overlay_replaces_group_when_strategy_given() -> None:
    """Switching chunking strategy drops the old strategy's keys (no leftover extra keys)."""
    merged = overlay(
        effective(), {"chunking": {"strategy": "recursive", "chunk_size": 500}}
    )
    assert "max_characters" not in merged["chunking"]
    assert PipelineConfig.model_validate(merged).chunking.strategy == "recursive"
    assert overlay({"a": {"x": 1, "y": 2}}, {"a": {"y": 3}}) == {"a": {"x": 1, "y": 3}}


def test_every_spec_group_has_documented_fields() -> None:
    """Every field of every spec group has a description, a default (selectors excepted) and a minimum when numeric."""
    meta = field_meta()
    groups = {m["group"] for m in meta.values()}
    assert groups == {
        "partition", "chunking", "visual_association", "summarization", "embedding",
        "vector_index", "retrieval", "generation", "evaluation", "pricing",
    }  # fmt: skip
    for path, m in meta.items():
        assert m["description"], path
        assert "default" in m or m["prompt_purpose"], path
        if m["type"] in ("integer", "number"):
            assert m["minimum"] is not None, path


def test_evaluation_experiment_limits_have_defaults_and_bounds() -> None:
    """Evaluation exposes case_concurrency (2) and max_llm_calls (500), both at least 1."""
    meta = field_meta()
    for path, default, unit in (
        ("evaluation.case_concurrency", 2, "cases"),
        ("evaluation.max_llm_calls", 500, "calls"),
    ):
        assert (meta[path]["default"], meta[path]["minimum"]) == (default, 1)
        assert meta[path]["unit"] == unit


def test_field_meta_flags_and_units() -> None:
    """field_meta carries units, per-field index flags and selector purposes."""
    meta = field_meta()
    assert meta["chunking.max_characters"]["unit"] == "characters"
    assert meta["partition.render_dpi"]["unit"] == "dpi"
    assert meta["chunking.max_characters"]["requires_new_index_variant"] is True
    assert meta["summarization.concurrency"]["requires_new_index_variant"] is False
    assert meta["retrieval.top_k"]["requires_new_index_variant"] is False
    assert meta["generation.prompt_version_id"]["prompt_purpose"] == "answer"
    assert meta["summarization.model"]["model_kind"] == "chat"
    assert meta["chunking.strategy"]["enum"] == ["title", "count", "recursive", "basic"]
    assert {"ef_construction", "max_neighbors", "ef_search"} <= {
        p.split(".")[1] for p in meta if p.startswith("vector_index.")
    }


def test_compare_lists_both_changes_and_flags() -> None:
    """Compare lists every differing path with its flag; the top-level flag is the OR."""
    a = effective()
    b = effective(
        chunking={"strategy": "recursive", "chunk_size": 500}, retrieval={"top_k": 3}
    )
    result = compare_configs(a, b)
    by_path = {c["path"]: c for c in result["changes"]}
    assert by_path["chunking.strategy"]["requires_new_index_variant"] is True
    assert by_path["retrieval.top_k"] == {
        "path": "retrieval.top_k", "group": "retrieval", "a": 8, "b": 3,
        "unit": "chunks", "requires_new_index_variant": False,
    }  # fmt: skip
    assert result["requires_new_index_variant"] is True
    only_retrieval = compare_configs(a, effective(retrieval={"top_k": 3}))
    assert only_retrieval["requires_new_index_variant"] is False
    assert compare_configs(a, a) == {"changes": [], "requires_new_index_variant": False}


def key(eff: dict, **kw: object) -> str:
    args = {
        "search_text_version_id": "v1",
        "search_text_hash": "h1",
        "diagnostic": None,
    }
    return index_variant_key(eff, **{**args, **kw})


def test_index_variant_key_ignores_runtime_knobs() -> None:
    """top_k and summarization concurrency never mint a new index variant."""
    base = key(effective())
    assert key(effective(retrieval={"top_k": 3})) == base
    assert (
        key(effective(summarization={"prompt_version_id": "v1", "concurrency": 2}))
        == base
    )


def test_index_variant_key_changes_for_chunk_size_prompt_hash_and_diagnostic() -> None:
    """Chunk size, the search_text prompt hash and the diagnostic flag each change the key."""
    base = key(effective())
    assert (
        key(effective(chunking={"strategy": "title", "max_characters": 3500})) != base
    )
    assert key(effective(), search_text_hash="h2") != base
    assert key(effective(), diagnostic="raw_text_only") != base


def test_flatten_keeps_lists_and_price_entries_as_leaves() -> None:
    """Lists and pricing.models entries are leaves, other groups flatten to dotted paths."""
    flat = flatten(
        effective(
            pricing={"models": {"m": {"input_per_1m": 1.5, "output_per_1m": None}}}
        )
    )
    assert flat["pricing.models.m"] == {"input_per_1m": 1.5, "output_per_1m": None}
    assert flat["partition.languages"] == ["eng"]


def test_estimate_cost_none_without_pricing() -> None:
    """A model with no price entry has no cost estimate (never 0)."""
    assert estimate_cost({"currency": "USD", "models": {}}, "m", 1000, 10) is None


def test_estimate_cost_zero_for_local_models() -> None:
    """A local (hf:, llama.cpp) model costs nothing, so a cost ceiling never stops on it."""
    assert estimate_cost({"models": {}}, "hf:org/name@aaaaaaa", 1000) == 0


def test_estimate_cost_exact_with_pricing() -> None:
    """Cost is exact Decimal arithmetic over per-million prices."""
    pricing = {"models": {"m": {"input_per_1m": 0.1, "output_per_1m": 0.5}}}
    assert estimate_cost(pricing, "m", 1_000_000, 2_000_000) == Decimal("1.1")
    assert estimate_cost(
        {"models": {"e": {"input_per_1m": 0.02, "output_per_1m": None}}}, "e", 500_000
    ) == Decimal("0.01")


def test_catalog_entries_cite_source_and_flag_unverified() -> None:
    """Every catalog entry has a source URL and a boolean verified flag; ids come from the project docs."""
    catalog = static_catalog()
    assert {"text-embedding-3-small", "gpt-6.2-astra"} <= set(catalog)
    for model_id, e in catalog.items():
        assert e["id"] == model_id
        assert e["source_url"].startswith("https://"), model_id
        assert isinstance(e["verified"], bool), model_id
        assert e["kind"] in ("chat", "embedding"), model_id
