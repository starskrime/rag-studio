import json

from app.evaluation.datasets import Rubric, content_hash, validate_cases


def hash_of(raws, manifest, rubric=None) -> str:
    cases, entries, issues = validate_cases(raws, manifest)
    assert issues == []
    return content_hash(cases, entries, rubric or Rubric())


def test_key_order_and_whitespace_do_not_change_hash(make_case, manifest) -> None:
    """Dict key order and JSON whitespace in the input never change the hash."""
    raw = make_case()
    reordered = json.loads(json.dumps(dict(reversed(raw.items())), indent=4))
    assert hash_of([raw], manifest) == hash_of([reordered], manifest)


def test_json_round_trip_is_stable(make_case, manifest) -> None:
    """Dump, load, validate, hash gives the original hash (GET-then-import)."""
    cases, entries, _ = validate_cases([make_case("a"), make_case("b")], manifest)
    rubric = Rubric(correctness="be exact")
    original = content_hash(cases, entries, rubric)
    body = json.loads(
        json.dumps(
            {
                "cases": [c.model_dump(mode="json") for c in cases],
                "source_manifest": [m.model_dump(mode="json") for m in entries],
                "rubric": rubric.model_dump(),
            }
        )
    )
    assert (
        hash_of(body["cases"], body["source_manifest"], Rubric(**body["rubric"]))
        == original
    )


def test_position_is_an_input(make_case, manifest) -> None:
    """Reordering cases changes the hash because position is the list index."""
    a, b = make_case("a"), make_case("b")
    assert hash_of([a, b], manifest) != hash_of([b, a], manifest)


def test_rubric_and_content_are_inputs(make_case, manifest) -> None:
    """A rubric edit or a question edit produces a new hash."""
    base = hash_of([make_case()], manifest)
    assert base != hash_of([make_case()], manifest, Rubric(abstention="say so"))
    assert base != hash_of([make_case(question="Other?")], manifest)


def test_defaults_are_dumped(make_case, manifest) -> None:
    """A missing optional field hashes the same as an explicit null or default."""
    short = make_case(evidence_anchors=[{"document_sha256": "a" * 64, "page": 1}])
    full = make_case(
        evidence_anchors=[
            {
                "document_sha256": "a" * 64,
                "page": 1,
                "section": None,
                "element": None,
                "bbox": None,
                "quote": None,
            }
        ]
    )
    del short["parent_case_id"]
    assert hash_of([short], manifest) == hash_of([full], manifest)


def test_note_is_not_an_input(make_case, manifest) -> None:
    """The hash function takes no note: only cases, manifest and rubric."""
    cases, entries, _ = validate_cases([make_case()], manifest)
    assert len(content_hash(cases, entries, Rubric())) == 64
