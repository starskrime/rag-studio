import pytest

from app.config import get_settings
from app.evaluation.datasets import validate_cases
from tests.unit.conftest import OTHER_SHA, SHA


def codes(issues) -> list[tuple[str, str | None, str]]:
    return [(i.code, i.case_id, i.path) for i in issues]


def test_valid_dataset_has_no_issues(make_case, manifest) -> None:
    """A well-formed dataset validates clean and returns typed cases."""
    cases, entries, issues = validate_cases(
        [make_case("c1"), make_case("c2")], manifest
    )
    assert issues == [] and [c.case_id for c in cases] == ["c1", "c2"]
    assert len(entries) == 2


def test_unanswerable_with_modality_none_is_valid(make_case, manifest) -> None:
    """An unanswerable case has no anchors and may use modality none."""
    raw = make_case("u1", answerable=False, evidence_anchors=[], modality="none")
    assert validate_cases([raw], manifest)[2] == []


def test_sha_is_normalised_to_lowercase(make_case, manifest) -> None:
    """An upper-case anchor sha is accepted and stored lower-case."""
    raw = make_case(evidence_anchors=[{"document_sha256": SHA.upper(), "page": 1}])
    cases, _, issues = validate_cases([raw], manifest)
    assert issues == [] and cases[0].evidence_anchors[0].document_sha256 == SHA


@pytest.mark.parametrize(
    ("override", "code", "path"),
    [
        (
            {"answerable": True, "evidence_anchors": []},
            "anchors_required",
            "cases[0].evidence_anchors",
        ),
        ({"answerable": False}, "anchors_forbidden", "cases[0].evidence_anchors"),
        (
            {"evidence_anchors": [{"document_sha256": SHA, "page": 0}]},
            "greater_than_equal",
            "cases[0].evidence_anchors[0].page",
        ),
        (
            {"evidence_anchors": [{"page": 1}]},
            "missing",
            "cases[0].evidence_anchors[0].document_sha256",
        ),
        (
            {"evidence_anchors": [{"document_sha256": "zz", "page": 1}]},
            "string_pattern_mismatch",
            "cases[0].evidence_anchors[0].document_sha256",
        ),
        (
            {
                "evidence_anchors": [
                    {
                        "document_sha256": SHA,
                        "page": 1,
                        "bbox": {"x0": 5, "y0": 0, "x1": 5, "y1": 9},
                    }
                ]
            },
            "bbox_order",
            "cases[0].evidence_anchors[0].bbox",
        ),
        (
            {
                "evidence_anchors": [
                    {
                        "document_sha256": SHA,
                        "page": 1,
                        "bbox": {"x0": 0, "y0": 9, "x1": 5, "y1": 2},
                    }
                ]
            },
            "bbox_order",
            "cases[0].evidence_anchors[0].bbox",
        ),
        (
            {
                "evidence_anchors": [
                    {"document_sha256": SHA, "page": 1, "chunk_id": "x"}
                ]
            },
            "extra_forbidden",
            "cases[0].evidence_anchors[0].chunk_id",
        ),
        (
            {
                "evidence_anchors": [
                    {"document_sha256": SHA, "page": 1, "element_id": "x"}
                ]
            },
            "extra_forbidden",
            "cases[0].evidence_anchors[0].element_id",
        ),
        (
            {
                "evidence_anchors": [
                    {"document_sha256": SHA, "page": 1, "chroma_id": "x"}
                ]
            },
            "extra_forbidden",
            "cases[0].evidence_anchors[0].chroma_id",
        ),
        (
            {
                "evidence_anchors": [
                    {"document_sha256": OTHER_SHA.replace("b", "c"), "page": 1}
                ]
            },
            "unknown_document",
            "cases[0].evidence_anchors[0].document_sha256",
        ),
        (
            {"evidence_anchors": [{"document_sha256": SHA}]},
            "page_required",
            "cases[0].evidence_anchors[0].page",
        ),
        (
            {
                "evidence_anchors": [
                    {
                        "document_sha256": OTHER_SHA,
                        "quote": "q",
                        "bbox": {"x0": 0, "y0": 0, "x1": 1, "y1": 1},
                    }
                ]
            },
            "bbox_not_pdf",
            "cases[0].evidence_anchors[0].bbox",
        ),
        (
            {"evidence_anchors": [{"document_sha256": OTHER_SHA}]},
            "anchor_unlocated",
            "cases[0].evidence_anchors[0].quote",
        ),
        ({"modality": "audio"}, "literal_error", "cases[0].modality"),
        ({"difficulty": "extreme"}, "literal_error", "cases[0].difficulty"),
        ({"case_id": "bad id!"}, "string_pattern_mismatch", "cases[0].case_id"),
        ({"unknown_field": 1}, "extra_forbidden", "cases[0].unknown_field"),
        ({"parent_case_id": "c1"}, "self_parent", "cases[0].parent_case_id"),
        ({"parent_case_id": "nope"}, "unknown_parent", "cases[0].parent_case_id"),
    ],
)
def test_each_rule_reports_code_path_and_case_id(
    make_case, manifest, override, code, path
) -> None:
    """Every validation rule yields exactly one issue with its code, bracket path and case id."""
    issues = validate_cases([make_case(**({"case_id": "c1"} | override))], manifest)[2]
    assert [(i.code, i.path, i.index) for i in issues] == [(code, path, 0)]
    assert issues[0].case_id == override.get("case_id", "c1")


def test_non_pdf_anchor_without_page_is_valid(make_case, manifest) -> None:
    """A non-PDF manifest entry allows page=None when a quote locates the evidence."""
    raw = make_case(evidence_anchors=[{"document_sha256": OTHER_SHA, "quote": "text"}])
    assert validate_cases([raw], manifest)[2] == []


def test_non_pdf_anchor_with_element_is_located(make_case, manifest) -> None:
    """An element alone counts as a locator for a non-PDF anchor."""
    anchor = {"document_sha256": OTHER_SHA, "element": {"kind": "table", "label": "T1"}}
    assert validate_cases([make_case(evidence_anchors=[anchor])], manifest)[2] == []


def test_all_issues_are_collected_across_cases(make_case, manifest) -> None:
    """Validation never stops at the first bad case."""
    raws = [
        make_case("c1", modality="x"),
        make_case("c2"),
        make_case("c3", answerable=False),
    ]
    assert codes(validate_cases(raws, manifest)[2]) == [
        ("literal_error", "c1", "cases[0].modality"),
        ("anchors_forbidden", "c3", "cases[2].evidence_anchors"),
    ]


def test_duplicate_case_id(make_case, manifest) -> None:
    """The second use of a case_id is flagged at its own index."""
    issues = validate_cases([make_case("c1"), make_case("c1")], manifest)[2]
    assert codes(issues) == [("duplicate_case_id", "c1", "cases[1].case_id")]


def test_forward_parent_is_accepted(make_case, manifest) -> None:
    """A parent defined later in the list resolves after the whole list is parsed."""
    raws = [make_case("c1", parent_case_id="c2"), make_case("c2")]
    assert validate_cases(raws, manifest)[2] == []


def test_two_case_parent_cycle(make_case, manifest) -> None:
    """A -> B -> A is reported for both members."""
    raws = [make_case("a", parent_case_id="b"), make_case("b", parent_case_id="a")]
    assert codes(validate_cases(raws, manifest)[2]) == [
        ("parent_cycle", "a", "cases[0].parent_case_id"),
        ("parent_cycle", "b", "cases[1].parent_case_id"),
    ]


def test_three_case_cycle_does_not_flag_a_tail(make_case, manifest) -> None:
    """A case that only points into a cycle is not itself part of it."""
    raws = [
        make_case("a", parent_case_id="b"),
        make_case("b", parent_case_id="c"),
        make_case("c", parent_case_id="a"),
        make_case("d", parent_case_id="a"),
    ]
    assert [i.case_id for i in validate_cases(raws, manifest)[2]] == ["a", "b", "c"]


def test_no_cases_and_too_many_cases(make_case, manifest, monkeypatch) -> None:
    """An empty list is no_cases; more than DATASET_MAX_CASES is too_many_cases."""
    assert codes(validate_cases([], manifest)[2]) == [("no_cases", None, "cases")]
    monkeypatch.setattr(get_settings(), "dataset_max_cases", 2)
    issues = validate_cases([make_case(f"c{i}") for i in range(3)], manifest)[2]
    assert codes(issues) == [("too_many_cases", None, "cases")]


def test_manifest_invalid_and_duplicate_sha(make_case) -> None:
    """A bad manifest entry or a repeated sha is manifest_invalid, with its own path."""
    bad = [{"document_sha256": "short", "filename": "x.pdf"}, {"document_sha256": SHA}]
    dup = [
        {"document_sha256": SHA, "filename": "a.pdf"},
        {"document_sha256": SHA, "filename": "b.pdf"},
    ]
    assert codes(validate_cases([make_case()], bad)[2])[0] == (
        "string_pattern_mismatch",
        None,
        "source_manifest[0].document_sha256",
    )
    issues = validate_cases([make_case()], dup)[2]
    assert codes(issues) == [
        ("manifest_invalid", None, "source_manifest[1].document_sha256")
    ]


def test_long_quote_is_rejected(make_case, manifest) -> None:
    """A quote over 2000 characters is a string_too_long issue at the quote path."""
    anchor = {"document_sha256": SHA, "page": 1, "quote": "x" * 2001}
    issues = validate_cases([make_case(evidence_anchors=[anchor])], manifest)[2]
    assert [i.code for i in issues] == ["string_too_long"]
