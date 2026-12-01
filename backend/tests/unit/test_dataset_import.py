import json

import pytest

from app.errors import ApiError
from app.evaluation.datasets import (
    Rubric,
    content_hash,
    parse_csv,
    parse_json,
    validate_cases,
)
from tests.unit.conftest import SHA

HEADER = "case_id,question,expected_answer,answer_criteria,modality,category,difficulty,answerable,parent_case_id,evidence_document_sha256,evidence_page,evidence_section,evidence_kind,evidence_label,evidence_bbox,evidence_quote,evidence_json"


def csv_bytes(
    *rows: str, header: str = HEADER, eol: str = "\n", bom: bool = False
) -> bytes:
    return (("﻿" if bom else "") + eol.join([header, *rows]) + eol).encode()


def good(
    case_id: str = "c1",
    question: str = "Why?",
    answerable: str = "true",
    evidence: str = f"{SHA},2,,,,,,",
) -> str:
    return f"{case_id},{question},ans,a|b|,text,facts,easy,{answerable},,{evidence}"


def fields(issues) -> list[tuple]:
    return [(i.row, i.field, i.code) for i in issues]


def test_csv_with_bom_and_crlf_parses() -> None:
    """A BOM and CRLF line endings do not break the header or the cells."""
    cases, typed, entries, issues = parse_csv(csv_bytes(good(), bom=True, eol="\r\n"))
    assert issues == [] and cases[0]["case_id"] == "c1"
    assert typed[0].answer_criteria == ["a", "b"]
    assert [(e.document_sha256, e.filename) for e in entries] == [
        (SHA, SHA[:12] + ".pdf")
    ]


def test_quoted_newline_keeps_the_text_and_row_numbers() -> None:
    """A quoted newline stays inside the question and does not shift later row numbers."""
    rows = [good("c1", '"line one\nline two"'), good("c2", "ok", "maybe")]
    cases, _, _, issues = parse_csv(csv_bytes(*rows))
    assert cases[0]["question"] == "line one\nline two"
    assert fields(issues) == [(3, "answerable", "invalid_boolean")]


@pytest.mark.parametrize("cell", ["=SUM(A1)", "+1", "-1", "@x"])
def test_formula_like_cells_are_stored_verbatim(cell) -> None:
    """Cells that start with = + - @ are kept exactly as given (never evaluated or escaped)."""
    cases, _, _, issues = parse_csv(csv_bytes(good(question=f'"{cell}"')))
    assert issues == [] and cases[0]["question"] == cell


def test_answerable_accepts_any_case_and_rejects_other_words() -> None:
    """TRUE and false are booleans; anything else is invalid_boolean at its row and column."""
    cases, _, _, issues = parse_csv(
        csv_bytes(
            good("a", answerable="TRUE"),
            good("b", answerable="false", evidence=",,,,,,,"),
            good("c", answerable="yes"),
        )
    )
    assert [c["answerable"] for c in cases[:2]] == [True, False]
    assert fields(issues) == [(4, "answerable", "invalid_boolean")]


def test_unknown_and_missing_columns_are_header_errors() -> None:
    """Header problems are reported on row 1, one per column."""
    header = HEADER.replace("difficulty,", "").replace("question", "question,extra")
    cases, _, _, issues = parse_csv(csv_bytes(header=header))
    assert cases == [] and fields(issues) == [
        (1, "extra", "unknown_column"),
        (1, "difficulty", "missing_column"),
    ]


def test_header_names_are_case_insensitive_and_blank_lines_skipped() -> None:
    """Headers match after strip and lower-casing; an empty line is skipped."""
    cases, _, _, issues = parse_csv((HEADER.upper() + "\n\n" + good() + "\n").encode())
    assert issues == [] and len(cases) == 1


def test_evidence_json_carries_two_anchors() -> None:
    """evidence_json supplies several anchors for one case."""
    anchors = json.dumps(
        [{"document_sha256": SHA, "page": 1}, {"document_sha256": SHA, "page": 2}]
    ).replace('"', '""')
    cases, _, _, issues = parse_csv(csv_bytes(good(evidence=f',,,,,,,"{anchors}"')))
    assert issues == [] and len(cases[0]["evidence_anchors"]) == 2


def test_flat_columns_and_evidence_json_conflict() -> None:
    """Filling both the flat evidence columns and evidence_json is evidence_conflict."""
    anchors = json.dumps([{"document_sha256": SHA, "page": 1}]).replace('"', '""')
    _, _, _, issues = parse_csv(csv_bytes(good(evidence=f'{SHA},2,,,,,,"{anchors}"')))
    assert fields(issues) == [(2, "evidence_json", "evidence_conflict")]


def test_flat_evidence_columns_map_errors_back_to_csv_columns() -> None:
    """Pydantic paths on a flat anchor come back as the CSV column names."""
    rows = [
        good("c1", evidence=f"{SHA},0,,,,,,"),
        good("c2", evidence=f"{SHA},1,,,Fig 1,,,"),
        good("c3", evidence=f'{SHA},1,,,,"3,1,2,5",,'),
    ]
    assert fields(parse_csv(csv_bytes(*rows))[3]) == [
        (2, "evidence_page", "greater_than_equal"),
        (3, "evidence_kind", "missing"),
        (4, "evidence_bbox", "bbox_order"),
    ]


def test_three_bad_rows_among_ten_give_exactly_three_row_numbers() -> None:
    """AC7 core: all bad rows are reported together and good rows add nothing."""
    rows = [good(f"c{i}") for i in range(10)]
    rows[2], rows[5], rows[8] = (
        good("c2", answerable="x"),
        good("c5", question=""),
        good("c8", evidence=",,,,,,,"),
    )
    issues = parse_csv(csv_bytes(*rows))[3]
    assert sorted({i.row for i in issues}) == [4, 7, 10]


def test_invalid_utf8_is_bad_encoding() -> None:
    """Undecodable bytes are a 422 bad_encoding, not a per-row error."""
    with pytest.raises(ApiError) as err:
        parse_csv(b"\xff\xfe\x00bad")
    assert (err.value.code, err.value.status_code) == ("bad_encoding", 422)
    with pytest.raises(ApiError):
        parse_json(b"\xff")


def test_json_import_equals_get_detail_shape_and_drops_metadata() -> None:
    """Version-detail metadata keys are ignored; the content keys survive; other keys are rejected."""
    body = {
        "id": "x",
        "dataset_id": "d",
        "revision": 2,
        "parent_version_id": None,
        "content_hash": "h",
        "note": "n",
        "created_at": "t",
        "name": "N",
        "description": "D",
        "source_manifest": [],
        "rubric": {},
        "cases": [],
    }
    assert parse_json(json.dumps(body).encode()) == {
        "name": "N",
        "description": "D",
        "source_manifest": [],
        "rubric": {},
        "cases": [],
    }
    for bad in (b"[]", b'{"cases": 1}', b'{"cases": [], "surprise": 1}', b"{nope"):
        with pytest.raises(ApiError) as err:
            parse_json(bad)
        assert err.value.status_code == 422


def test_csv_and_json_of_the_same_dataset_hash_equally() -> None:
    """AC8: a single-anchor dataset gives one hash through CSV and through JSON."""
    cases, typed, entries, issues = parse_csv(
        csv_bytes(
            good("c1"), good("c2", evidence=f'{SHA},3,Sec,table,T1,"1,2,3,4",quote,')
        )
    )
    assert issues == []
    csv_hash = content_hash(typed, entries, Rubric())
    body = {
        "source_manifest": [e.model_dump(mode="json") for e in entries],
        "cases": cases,
    }
    parsed = parse_json(json.dumps(body).encode())
    json_cases, json_manifest, _ = validate_cases(
        parsed["cases"], parsed["source_manifest"]
    )
    assert (
        content_hash(json_cases, json_manifest, Rubric(**parsed["rubric"])) == csv_hash
    )


def test_csv_validates_against_the_base_manifest_plus_its_own_documents() -> None:
    """An existing dataset's manifest is kept first and a new CSV document is appended, in one validation."""
    old = {"document_sha256": "b" * 64, "filename": "old.pdf", "format": "pdf"}
    _, _, entries, issues = parse_csv(csv_bytes(good()), [old])
    assert issues == []
    assert [e.document_sha256 for e in entries] == ["b" * 64, SHA]


@pytest.mark.parametrize(
    "body", ['{"cases": [], "source_manifest": 5}', '{"cases": [], "name": 3}']
)
def test_parse_json_rejects_mistyped_top_level_keys(body):
    """A wrongly typed name or manifest is a 422, not a 500."""
    with pytest.raises(ApiError) as error:
        parse_json(body.encode())
    assert error.value.status_code == 422


def test_parse_csv_oversized_field_is_422():
    """A cell over the csv module's field limit is a 422 invalid_csv, not a 500."""
    with pytest.raises(ApiError) as error:
        parse_csv(csv_bytes(good(question="x" * 140000)))
    assert error.value.code == "invalid_csv"
