import json
import re
from pathlib import Path

import pytest

from app.evaluation import metrics
from app.evaluation.metrics import (
    aggregate_variant,
    anchor_cover,
    percentile,
    result_metrics,
)

FIXTURE = Path(__file__).parent.parent / "fixtures" / "metrics_handcalc.json"
SHA = "a" * 64


def build_rows(spec: dict, ks: list[int]) -> list[dict]:
    """Turn compact row specs into aggregate rows through the real result_metrics."""
    out = []
    for r in spec["rows"]:
        case = {"answerable": True, "anchors": 1} | spec.get("cases", {}).get(
            r["case"], {}
        )
        row = {
            "repetition": r["rep"],
            "status": r["status"],
            "answerable": case["answerable"],
            "total_ms": r.get("total_ms"),
            "cost_usd": r.get("cost"),
            "usage": {"llm_calls": r.get("calls", 0)},
            "metrics": None,
            "judge": None,
        }
        if r.get("tokens"):
            row["usage"]["answer"] = {
                "input_tokens": r["tokens"][0],
                "output_tokens": r["tokens"][1],
            }
        if r["status"] == "succeeded":
            key = f"{r['case']}-{r['rep']}"
            covers = r["cover"]
            anchors = [
                {"document_sha256": SHA, "page": i + 1} for i in range(case["anchors"])
            ]
            chunks = {
                f"{key}-{rank}": {
                    "document_sha256": SHA,
                    "pages": [i + 1 for i in cover] or [99],
                    "section_path": [],
                    "modalities": [],
                    "bboxes": [],
                }
                for rank, cover in enumerate(covers, 1)
                if rank != r.get("missing_chunk")
            }
            persisted = {
                "candidates": [
                    {"rank": k, "chunk_id": f"{key}-{k}"}
                    for k in range(1, len(covers) + 1)
                ],
                "selected_sources": [
                    {"source_id": s, "chunk_id": f"{key}-{rank}"}
                    for s, rank in r["selected"].items()
                ],
                "citations": {
                    "valid": {s: [[0, 1]] for s in r["cites"]},
                    "invalid": [{"source_id": s} for s in r["invalid"]],
                },
            }
            row["metrics"] = result_metrics(
                persisted,
                {"answerable": case["answerable"], "anchors": anchors},
                chunks,
                0.5,
                spec["ks"],
            )
        out.append(row)
    return out


def lookup(result: dict, path: str):
    for part in path.split("."):
        result = result[part]
    return result


def check(result: dict, expected: dict) -> None:
    for path, want in expected.items():
        assert want["derivation"], path
        got = lookup(result, path)
        for key, value in want.items():
            if key == "derivation":
                continue
            actual = got if not isinstance(got, dict) else got.get(key)
            if not isinstance(got, dict):
                assert key == "value", path
            if isinstance(value, float):
                assert actual == pytest.approx(value, abs=1e-9), (path, key)
            else:
                assert actual == value, (path, key)


def test_fixture_matches_hand_calculation():
    """Every number derived by hand in the fixture equals what aggregate_variant computes, and its sums match its inputs."""
    spec = json.loads(FIXTURE.read_text())
    result = aggregate_variant(build_rows(spec, spec["ks"]), spec["ks"])
    check(result, spec["expected"])
    ok = [r for r in spec["rows"] if r["status"] == "succeeded"]
    tokens = [r["tokens"] or [0, 0] for r in ok]
    assert sum(t[0] for t in tokens) == spec["expected"]["tokens.prompt"]["value"]
    assert sum(t[1] for t in tokens) == spec["expected"]["tokens.completion"]["value"]
    assert sum(float(r["cost"]) for r in ok) == pytest.approx(
        spec["expected"]["cost.query"]["value"]
    )
    assert len(spec["rows"]) == spec["expected"]["counts.planned"]["value"]


@pytest.mark.parametrize(
    ("citations", "abstained"),
    [({"refused": True}, True), ({"refused": False}, False), ({}, False)],
)
def test_model_refusal_counts_as_abstention(citations, abstained):
    """A model refusal with evidence in hand is an abstention; rows stored before the flag existed still read as answers."""
    row = {
        "selected_sources": [{"chunk_id": "c", "source_id": "S1"}],
        "candidates": [],
        "citations": {"valid": [], "invalid": []} | citations,
    }
    assert result_metrics(row, {"anchors": []}, {}, 0.5, [1])["abstained"] is abstained


def test_unavailable_is_null_never_zero():
    """Each missing-data branch reports null with its reason, and the partial-failure counts hold."""
    spec = json.loads(FIXTURE.read_text())
    for branch in spec["branches"].values():
        branch = {"cases": spec["cases"]} | branch
        check(
            aggregate_variant(build_rows(branch, branch["ks"]), branch["ks"]),
            branch["expected"],
        )


def test_empty_inputs_return_all_unavailable():
    """With no rows no metric invents a value: every metric object is null with a reason."""
    result = aggregate_variant([], (1, 3))
    found = []

    def walk(node):
        if isinstance(node, dict) and "value" in node and "kind" in node:
            found.append(node)
        elif isinstance(node, dict):
            for child in node.values():
                walk(child)

    walk(result)
    assert len(found) > 10
    assert all(m["value"] is None and m["unavailable_reason"] for m in found)
    assert result["counts"] == {"planned": 0, "succeeded": 0, "failed": 0, "not_run": 0}


def test_judge_scores_label_human_overrides_and_partial():
    """Judge aggregates use score/2, report human overrides and partial coverage, and say judge_not_run when none."""
    no_hits = {
        "anchors_total": 1,
        "covered_at": {},
        "reciprocal_rank": 0.0,
        "citations_total": 0,
        "citations_valid": 0,
        "citations_on_anchor": 0,
        "abstained": False,
        "unavailable_reason": None,
    }
    base = {
        "repetition": 1,
        "status": "succeeded",
        "answerable": True,
        "total_ms": 1,
        "cost_usd": "0",
        "usage": {"llm_calls": 0},
        "metrics": no_hits,
    }
    rows = [
        base
        | {
            "judge": {
                "correctness": {"score": 2, "source": "judge"},
                "faithfulness": {"score": 1, "source": "human"},
                "abstained": False,
                "cost_usd": "0.5",
            }
        },
        base
        | {
            "judge": {
                "correctness": {"score": 1, "source": "human"},
                "faithfulness": {"score": 1, "source": "human"},
                "abstained": True,
                "cost_usd": "0.25",
            }
        },
        base | {"judge": None},
    ]
    judge = aggregate_variant(rows, ())["judge"]
    assert (
        judge["correctness"]["value"] == pytest.approx(0.75)
        and judge["correctness"]["kind"] == "judge"
    )
    assert (
        judge["correctness"]["human_overridden"] == 1
        and judge["correctness"]["partial"] is True
    )
    assert judge["correctness_full"]["value"] == pytest.approx(0.5)
    assert judge["faithfulness"]["kind"] == "human"
    assert judge["false_abstention"]["value"] == pytest.approx(0.5)
    assert aggregate_variant(rows, ())["cost"]["judge"]["value"] == pytest.approx(0.75)
    none_judged = aggregate_variant([base | {"judge": None}], ())["judge"]
    assert none_judged["correctness"]["unavailable_reason"] == "judge_not_run"


def box(x0, y0, x1, y1):
    return {"x0": x0, "y0": y0, "x1": x1, "y1": y1}


def chunk(**kw):
    return {
        "document_sha256": SHA,
        "pages": [2],
        "section_path": [],
        "modalities": [],
        "bboxes": [],
    } | kw


def test_anchor_cover_bbox_overlap_threshold():
    """The cover rule names its basis, needs the bbox overlap share, and never falls through to a weaker rule."""
    anchor = {
        "document_sha256": SHA,
        "page": 2,
        "bbox": box(0, 0, 10, 10),
        "section": "Intro",
    }
    page2 = lambda b: chunk(
        bboxes=[{"element_id": "e", "page": 2, "bbox_pts": b}], section_path=["Intro"]
    )
    assert anchor_cover(anchor, page2([0, 0, 10, 4]), 0.5) is None
    assert anchor_cover(anchor, page2([0, 0, 10, 6]), 0.5) == "bbox"
    assert (
        anchor_cover(anchor, page2([10, 0, 20, 10]), 0.0) is None
    )  # touching edges: area 0
    assert (
        anchor_cover(anchor, chunk(section_path=["Intro"]), 0.5) is None
    )  # section matches, the bbox rule decides
    tall = page2([0, 0, 6, 300])  # a tall stored box, points as stored
    assert (
        anchor_cover(
            {"document_sha256": SHA, "page": 2, "bbox": box(0, 0, 10, 10)}, tall, 0.5
        )
        == "bbox"
    )


def test_anchor_cover_section_element_page_and_document():
    """Section, element and page anchors give their own basis; another page or document does not cover."""
    sec = {"document_sha256": SHA, "page": 2, "section": "  methods  "}
    assert anchor_cover(sec, chunk(section_path=["Methods", "Setup"]), 0.5) == "section"
    assert anchor_cover(sec, chunk(section_path=["Methods and more"]), 0.5) is None
    assert anchor_cover(sec, chunk(section_path=["methods"]), 0.5) == "section"
    el = {"document_sha256": SHA, "page": 2, "element": {"kind": "table"}}
    assert anchor_cover(el, chunk(modalities=["text", "table"]), 0.5) == "element"
    assert anchor_cover(el, chunk(modalities=None), 0.5) is None
    assert anchor_cover({"document_sha256": SHA, "page": 2}, chunk(), 0.5) == "page"
    assert anchor_cover({"document_sha256": SHA}, chunk(), 0.5) == "page"
    assert anchor_cover({"document_sha256": SHA, "page": 3}, chunk(), 0.5) is None
    assert anchor_cover({"document_sha256": "b" * 64, "page": 2}, chunk(), 0.5) is None


def test_percentile_nearest_rank_n1_n2_n20():
    """Nearest rank gives the only value for n=1, the larger for p95 at n=2, and the 10th and 19th for n=20."""
    assert percentile([7], 0.5) == 7 and percentile([7], 0.95) == 7
    assert percentile([1, 2], 0.5) == 1 and percentile([1, 2], 0.95) == 2
    values = list(range(1, 21))
    assert percentile(values, 0.5) == 10 and percentile(values, 0.95) == 19


def test_no_significance_wording():
    """The metric module and the fixture make no significance or ranking claim."""
    text = Path(metrics.__file__).read_text() + FIXTURE.read_text()
    assert not re.search(
        r"significant|p-value|\bbest\b|\bwinner\b", text, re.IGNORECASE
    )


def test_doc_examples_match_fixture():
    """Every hand-derived value and derivation text of the fixture appears verbatim in docs/evaluation.md."""
    doc = (FIXTURE.parents[3] / "docs" / "evaluation.md").read_text()
    spec = json.loads(FIXTURE.read_text())
    cases = [spec["expected"], *(b["expected"] for b in spec["branches"].values())]
    for expected in cases:
        for key, item in expected.items():
            assert f"`{key}`" in doc and item["derivation"] in doc, key


def test_judge_cost_reason_separates_not_run_from_missing_cost():
    """No judged rows is judge_not_run; a judged row without a cost is rows_missing_cost, never a partial sum."""
    from app.evaluation.metrics import total_cost

    assert (
        total_cost([], "judge", "judge_not_run")["unavailable_reason"]
        == "judge_not_run"
    )
    partial = total_cost(["0.1", None], "judge", "judge_not_run")
    assert (
        partial["unavailable_reason"] == "rows_missing_cost"
        and partial["value"] is None
    )
