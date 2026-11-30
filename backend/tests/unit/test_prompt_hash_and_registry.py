import hashlib
import json
from pathlib import Path

import pytest

from app.prompts import (
    PURPOSES,
    SAMPLE_VALUES,
    SECURITY_BOUNDARIES,
    check_template,
    content_hash,
    variable_schema_for,
)

SPEC = Path(__file__).parents[3] / "RAG_STUDIO_SPEC.md"

# Variable sets the consumer tickets (T10, T14, T15, T18) pass, as (required, untrusted).
TICKET_VARIABLES = {
    "search_text": {
        "section_path": (True, False),
        "original_text": (True, True),
        "table_html": (False, True),
        "asset_labels": (False, True),
    },
    "query_rewrite": {"history": (True, True), "question": (True, True)},
    "answer": {
        "question": (True, True),
        "evidence_text": (True, True),
        "history": (False, True),
    },
    "eval_judge": {
        "question": (True, True),
        "answer_criteria": (True, True),
        "candidate_answer": (True, True),
        "evidence_text": (False, True),
        "rubric": (False, False),
    },
}


def test_hash_is_stable_across_key_order() -> None:
    """Dict key order does not change the hash."""
    a = content_hash(
        {"system": "s", "user": "u"},
        [{"name": "x", "required": True, "untrusted": False}],
    )
    b = content_hash(
        {"user": "u", "system": "s"},
        [{"untrusted": False, "required": True, "name": "x"}],
    )
    assert a == b


def test_hash_matches_canonical_sha256() -> None:
    """The hash is sha256 of the compact, sorted, non-ASCII-preserving JSON."""
    template, schema = {"system": "é", "user": "u"}, []
    raw = json.dumps(
        {"template": template, "variable_schema": schema},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    assert content_hash(template, schema) == hashlib.sha256(raw.encode()).hexdigest()


def test_hash_changes_with_template_or_schema() -> None:
    """Either input changes the digest."""
    base = content_hash({"system": "s", "user": "u"}, [])
    assert content_hash({"system": "s2", "user": "u"}, []) != base
    assert (
        content_hash(
            {"system": "s", "user": "u"},
            [{"name": "x", "required": False, "untrusted": False}],
        )
        != base
    )


@pytest.mark.parametrize("purpose", list(TICKET_VARIABLES))
def test_every_seed_passes_its_own_check(purpose: str) -> None:
    """Each purpose's seed template is valid against the live registry."""
    assert check_template(purpose, PURPOSES[purpose].seed) == []


def test_search_text_system_equals_spec_blockquote() -> None:
    """The seed system text is the spec blockquote byte for byte."""
    lines = (
        SPEC.read_text(encoding="utf-8").split("Default prompt seed", 1)[1].splitlines()
    )
    quote = next(line for line in lines if line.startswith("> "))
    assert PURPOSES["search_text"].seed["system"] == quote.removeprefix("> ")


def test_sample_values_cover_every_variable() -> None:
    """Preview has a sample for each declared variable and a boundary exists per purpose."""
    for purpose, definition in PURPOSES.items():
        assert set(SAMPLE_VALUES[purpose]) == {v.name for v in definition.variables}
        assert SECURITY_BOUNDARIES[purpose]


def test_registry_matches_ticket_variable_sets() -> None:
    """The registry declares exactly the variables, flags included, the tickets name."""
    got = {
        p: {v.name: (v.required, v.untrusted) for v in d.variables}
        for p, d in PURPOSES.items()
    }
    assert got == TICKET_VARIABLES


def test_variable_schema_for_lists_referenced_plus_required() -> None:
    """Schema holds referenced variables and required ones, in registry order."""
    schema = variable_schema_for(
        "search_text", {"system": "x", "user": "{{table_html}}"}
    )
    assert [v["name"] for v in schema] == [
        "section_path",
        "original_text",
        "table_html",
    ]
    assert schema[2] == {"name": "table_html", "required": False, "untrusted": True}
