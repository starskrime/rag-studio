"""Evaluation dataset routes over a migrated file DB: create, version, import, diff, archive."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app.api import evaluation_datasets
from app.config import get_settings
from app.db import session_scope
from app.evaluation.datasets import Rubric, content_hash, validate_cases
from app.main import app
from app.models import DatasetVersion, EvaluationCase, EvaluationDataset

URL = "/api/v1/evaluation-datasets"
SHA = "a" * 64
MANIFEST = [{"document_sha256": SHA, "filename": "paper.pdf"}]
CSV_HEADER = "case_id,question,expected_answer,answer_criteria,modality,category,difficulty,answerable,evidence_document_sha256,evidence_page"


@pytest.fixture
def api(migrated_db, storage_root):
    return TestClient(app)


def case(case_id="c1", **fields) -> dict:
    return {
        "case_id": case_id,
        "question": f"Question {case_id}?",
        "expected_answer": "An answer.",
        "answer_criteria": [],
        "evidence_anchors": [{"document_sha256": SHA, "page": 1}],
        "modality": "text",
        "category": "facts",
        "difficulty": "easy",
        "answerable": True,
        **fields,
    }


def body(*cases: dict, **extra) -> dict:
    return {"source_manifest": MANIFEST, "rubric": {}, "cases": list(cases), **extra}


def create(api, name="Paper", *cases: dict) -> dict:
    r = api.post(URL, json={"name": name, **body(*(cases or (case(),)))})
    assert r.status_code == 201, r.text
    return r.json()


def save(api, dataset_id, parent, *cases: dict, **extra):
    return api.post(
        f"{URL}/{dataset_id}/versions",
        json=body(*cases, parent_version_id=parent, note="", **extra),
    )


def detail(api, dataset_id, version_id) -> dict:
    return api.get(f"{URL}/{dataset_id}/versions/{version_id}").json()


def error(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def count(model) -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(model))


def case_rows(version_id: str) -> list[tuple]:
    with session_scope() as s:
        return [
            tuple(r)
            for r in s.execute(
                text(
                    "SELECT * FROM evaluation_cases WHERE version_id = :v ORDER BY position"
                ),
                {"v": version_id},
            )
        ]


def csv_row(case_id: str, **fields) -> str:
    cells = {
        "case_id": case_id,
        "question": f"Question {case_id}?",
        "expected_answer": "An answer.",
        "answer_criteria": "",
        "modality": "text",
        "category": "facts",
        "difficulty": "easy",
        "answerable": "true",
        "evidence_document_sha256": SHA,
        "evidence_page": "1",
        **fields,
    }
    return ",".join(cells[h] for h in CSV_HEADER.split(","))


def upload_csv(api, *rows: str, **form):
    data = ("\n".join([CSV_HEADER, *rows]) + "\n").encode()
    return api.post(
        f"{URL}/import",
        data={"format": "csv", **form},
        files={"file": ("cases.csv", data)},
    )


def test_create_returns_version_one_with_a_recomputable_hash(api):
    """AC2: version 1 is stored and its hash is recomputable; a second same-name create is 409."""
    out = create(api)
    version = detail(api, out["dataset"]["id"], out["version"]["id"])
    cases, manifest, _ = validate_cases(version["cases"], version["source_manifest"])
    assert version["revision"] == 1 and out["version"]["case_count"] == 1
    assert (
        content_hash(cases, manifest, Rubric(**version["rubric"]))
        == (version["content_hash"])
    )
    r = api.post(URL, json={"name": "Paper"})
    assert error(r) == (409, "dataset_name_taken")


def test_edit_creates_version_two_and_leaves_version_one_untouched(api):
    """AC3 and the mandatory immutability test: v2 shares case ids with v1, v1 rows are byte-identical."""
    out = create(api, "Paper", case("c1"), case("c2"))
    ds, v1 = out["dataset"]["id"], out["version"]["id"]
    before, v1_json = case_rows(v1), detail(api, ds, v1)
    r = save(api, ds, v1, case("c1", question="Edited?"), case("c2"))
    assert r.status_code == 201
    v2 = r.json()
    assert (v2["revision"], v2["parent_version_id"]) == (2, v1)
    assert case_rows(v1) == before and detail(api, ds, v1) == v1_json
    assert [c["case_id"] for c in detail(api, ds, v2["id"])["cases"]] == ["c1", "c2"]
    assert v2["content_hash"] != v1_json["content_hash"]


def test_stale_parent_and_identical_content_rules(api):
    """AC4: stale parent is 409 with the latest id; known content is a 200 no-op, including an old version's."""
    out = create(api, "Paper", case("c1"))
    ds, v1 = out["dataset"]["id"], out["version"]["id"]
    v2 = save(api, ds, v1, case("c1", question="Edited?")).json()["id"]
    stale = save(api, ds, v1, case("c1", question="Third?"))
    assert error(stale) == (409, "stale_parent")
    assert stale.json()["error"]["details"] == {"latest_version_id": v2}
    same = save(api, ds, v2, case("c1", question="Edited?"))
    assert (same.status_code, same.json()["id"]) == (200, v2)
    old = save(api, ds, v2, case("c1"))
    assert (old.status_code, old.json()["id"]) == (200, v1)
    assert api.get(f"{URL}/{ds}/versions").json()["total"] == 2


def test_invalid_cases_report_every_problem_and_write_nothing(api):
    """AC6: one 422 lists each bad case and field together; no rows are written."""
    bad = [
        case("c1", question=""),
        case("c2", modality="video"),
        case("c3", evidence_anchors=[]),
        case("c4", evidence_anchors=[{"document_sha256": "b" * 64, "page": 1}]),
        case("c5", surprise=1),
        case("c6"),
        case("c6"),
    ]
    r = api.post(URL, json={"name": "Bad", **body(*bad)})
    assert error(r) == (422, "invalid_cases")
    found = {(d["path"], d["code"]) for d in r.json()["error"]["details"]}
    assert {p for p, _ in found} >= {
        "cases[0].question",
        "cases[1].modality",
        "cases[2].evidence_anchors",
        "cases[3].evidence_anchors[0].document_sha256",
        "cases[4].surprise",
        "cases[6].case_id",
    }
    assert (count(EvaluationDataset), count(DatasetVersion), count(EvaluationCase)) == (
        0,
        0,
        0,
    )


def test_csv_dry_run_lists_bad_rows_and_real_import_writes_nothing(api):
    """AC7: 10 rows with 3 bad ones: dry run is 200 valid:false, the real import is 422 invalid_import, zero rows."""
    rows = [csv_row(f"c{i}") for i in range(10)]
    rows[1] = csv_row("c1", modality="bogus")
    rows[4] = csv_row("c4", answerable="maybe")
    rows[7] = csv_row("c7", difficulty="x")
    dry = upload_csv(api, *rows, dry_run="true")
    assert dry.status_code == 200 and dry.json()["valid"] is False
    assert [e["row"] for e in dry.json()["errors"]] == [3, 6, 9]
    real = upload_csv(api, *rows, name="Imported", dry_run="false")
    assert error(real) == (422, "invalid_import")
    assert real.json()["error"]["details"] == dry.json()["errors"]
    assert (count(EvaluationDataset), count(DatasetVersion), count(EvaluationCase)) == (
        0,
        0,
        0,
    )


def test_detail_json_and_csv_import_give_the_same_hash(api):
    """AC8: the version detail re-imports to the same hash and a single-anchor CSV hashes like its JSON."""
    two = case(
        "c2", evidence_anchors=[{"document_sha256": SHA, "page": p} for p in (1, 2)]
    )
    manifest = [{"document_sha256": SHA, "filename": SHA[:12] + ".pdf"}]
    out = api.post(
        URL, json={"name": "A", **body(case("c1"), two, source_manifest=manifest)}
    ).json()
    original = detail(api, out["dataset"]["id"], out["version"]["id"])
    again = api.post(
        f"{URL}/import",
        data={"format": "json", "name": "B"},
        files={"file": ("d.json", json.dumps(original).encode())},
    )
    assert again.status_code == 201
    assert again.json()["version"]["content_hash"] == original["content_hash"]
    single = upload_csv(api, csv_row("c1"), name="D").json()["version"]
    json_single = api.post(
        URL, json={"name": "E", **body(case("c1"), source_manifest=manifest)}
    ).json()["version"]
    assert single["content_hash"] == json_single["content_hash"]


def test_evidence_json_column_carries_two_anchors(api):
    """AC8: a CSV evidence_json cell stores a multi-anchor case."""
    cells = csv_row("c1", evidence_document_sha256="", evidence_page="")
    anchors = json.dumps([{"document_sha256": SHA, "page": p} for p in (1, 2)])
    data = f'{CSV_HEADER},evidence_json\n{cells},"{anchors.replace(chr(34), chr(34) * 2)}"\n'
    r = api.post(
        f"{URL}/import",
        data={"format": "csv", "name": "Multi"},
        files={"file": ("c.csv", data.encode())},
    )
    assert r.status_code == 201, r.text
    v = r.json()["version"]
    stored = detail(api, r.json()["dataset"]["id"], v["id"])["cases"][0]
    assert [a["page"] for a in stored["evidence_anchors"]] == [1, 2]


def test_formula_like_cell_is_stored_and_returned_verbatim(api):
    """AC9: a cell starting with = is never evaluated, escaped or altered on the way through."""
    r = upload_csv(api, csv_row("c1", question="=1+1"), name="Formula")
    out = r.json()
    cases = detail(api, out["dataset"]["id"], out["version"]["id"])["cases"]
    assert cases[0]["question"] == "=1+1"


def test_diff_reports_added_removed_and_changed_in_both_directions(api):
    """AC10: the diff against an older version names added, removed and changed cases, and flips when reversed."""
    out = create(api, "Paper", case("c1"), case("c2"))
    ds, v1 = out["dataset"]["id"], out["version"]["id"]
    v2 = save(api, ds, v1, case("c1", difficulty="hard"), case("c3")).json()["id"]
    forward = api.get(f"{URL}/{ds}/versions/{v2}/diff", params={"against": v1}).json()
    assert forward["added"] == ["c3"] and forward["removed"] == ["c2"]
    assert forward["changed"] == [
        {"case_id": "c1", "fields": {"difficulty": {"before": "easy", "after": "hard"}}}
    ]
    assert (forward["unchanged_count"], forward["manifest_changed"]) == (0, False)
    back = api.get(f"{URL}/{ds}/versions/{v1}/diff", params={"against": v2}).json()
    assert back["added"] == ["c2"] and back["removed"] == ["c3"]
    assert api.get(f"{URL}/{ds}/versions/{v1}/diff").status_code == 422


def test_archive_hides_the_dataset_and_blocks_saves(api):
    """Archiving is idempotent, hides the dataset from the default list and makes saves 409."""
    out = create(api)
    ds, v1 = out["dataset"]["id"], out["version"]["id"]
    first = api.post(f"{URL}/{ds}/archive").json()
    assert api.post(f"{URL}/{ds}/archive").json()["archived_at"] == first["archived_at"]
    assert api.get(URL).json()["items"] == []
    listed = api.get(URL, params={"include_archived": "true"}).json()["items"]
    assert [i["id"] for i in listed] == [ds]
    assert listed[0]["latest_version"]["case_count"] == 1
    assert listed[0]["latest_version"]["answerable_count"] == 1
    assert error(save(api, ds, v1, case("c9"))) == (409, "dataset_archived")


def test_list_paginates_and_versions_can_include_cases(api):
    """Pagination reports total, limit and offset; include=cases adds the content to each version."""
    for n in range(3):
        create(api, f"D{n}")
    page = api.get(URL, params={"limit": 2, "offset": 1}).json()
    assert (len(page["items"]), page["total"], page["limit"], page["offset"]) == (
        2,
        3,
        2,
        1,
    )
    ds = page["items"][0]["id"]
    plain = api.get(f"{URL}/{ds}/versions").json()["items"][0]
    full = api.get(f"{URL}/{ds}/versions", params={"include": "cases"}).json()["items"][
        0
    ]
    assert "cases" not in plain and full["cases"][0]["case_id"] == "c1"


def test_version_of_another_dataset_is_404(api):
    """A version id under the wrong dataset is not found, for the detail and the diff."""
    a, b = create(api, "A"), create(api, "B")
    a_id, b_id = a["dataset"]["id"], b["dataset"]["id"]
    assert api.get(f"{URL}/{a_id}/versions/{b['version']['id']}").status_code == 404
    r = api.get(
        f"{URL}/{a_id}/versions/{a['version']['id']}/diff",
        params={"against": b["version"]["id"]},
    )
    assert r.status_code == 404 and b_id != a_id


def test_oversize_upload_is_413(api):
    """An upload past DATASET_IMPORT_MAX_BYTES is rejected with import_too_large."""
    r = api.post(
        f"{URL}/import",
        data={"format": "csv", "name": "Big"},
        files={"file": ("big.csv", b"x" * 2_097_153)},
    )
    assert error(r) == (413, "import_too_large")


def test_import_body_is_cut_off_while_streaming(api, monkeypatch):
    """An import body past the upload cap is refused before the form is spooled to disk."""
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    get_settings.cache_clear()
    r = api.post(
        f"{URL}/import",
        data={"format": "csv", "name": "Big"},
        files={"file": ("big.csv", b"x" * 3 * 1024 * 1024)},
    )
    assert error(r) == (413, "file_too_large")


def test_seed_import_is_created_once_then_a_no_op(api, tmp_path, monkeypatch):
    """seed=transformer-v1 creates the dataset (201) and a second call is the identical no-op (200); other seeds are 404."""
    seed = tmp_path / "seed.json"
    seed.write_text(
        json.dumps(
            {
                "name": "Tiny",
                **body(case("s1"), case("s2", answerable=False, evidence_anchors=[])),
            }
        )
    )
    monkeypatch.setitem(evaluation_datasets.SEEDS, "transformer-v1", seed)
    first = api.post(f"{URL}/import", data={"seed": "transformer-v1"})
    again = api.post(f"{URL}/import", data={"seed": "transformer-v1"})
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["version"]["id"] == again.json()["version"]["id"]
    assert first.json()["dataset"]["name"] == "Tiny"
    assert (first.json()["created"], again.json()["created"]) == (True, False)
    assert first.json()["version"]["answerable_count"] == 1
    assert error(api.post(f"{URL}/import", data={"seed": "nope"})) == (
        404,
        "unknown_seed",
    )


def test_bundled_transformer_seed_imports_and_lists_real_counts(api):
    """The real bundled seed imports once (201, then 200 no-op) and the list shows its real case counts."""
    first = api.post(f"{URL}/import", data={"seed": "transformer-v1"})
    again = api.post(f"{URL}/import", data={"seed": "transformer-v1"})
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["version"]["case_count"] >= 20
    assert again.json()["created"] is False
    listed = api.get(URL).json()["items"][0]
    assert (
        listed["latest_version"]["case_count"] == first.json()["version"]["case_count"]
    )
    assert (
        0
        < listed["latest_version"]["answerable_count"]
        < listed["latest_version"]["case_count"]
    )


def test_empty_dataset_reads_back_and_gets_its_first_version_from_no_parent(api):
    """A dataset made in the UI starts with no version, reads back by id, and r1 saves with no parent."""
    r = api.post(URL, json={"name": " Manual ", "description": "by hand"})
    assert r.status_code == 201, r.text
    assert r.json()["version"] is None
    ds = r.json()["dataset"]["id"]
    read = api.get(f"{URL}/{ds}").json()
    assert (read["name"], read["description"]) == ("Manual", "by hand")
    assert api.get(f"{URL}/{ds}/versions").json()["total"] == 0
    first = save(api, ds, None, case("c1"))
    assert (first.status_code, first.json()["revision"]) == (201, 1)
    second = save(api, ds, first.json()["id"], case("c1"), case("c2"))
    assert (second.status_code, second.json()["revision"]) == (201, 2)
    assert error(api.get(f"{URL}/missing")) == (404, "dataset_not_found")
