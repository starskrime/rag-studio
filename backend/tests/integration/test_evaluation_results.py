# ruff: noqa: F811
"""Metric persistence, the aggregate and case views and the drilldown over real Chroma, a file DB and the fake chat model."""

from statistics import mean
from uuid import UUID

import pytest
from sqlalchemy import delete, select, update

from app.ai import FAIL_MARKER
from app.db import session_scope, write_with_retry
from app.evaluation.metrics import percentile
from app.experiments.run import run_experiment_task
from app.models import (
    Chunk,
    Document,
    EvaluationResult,
    EvaluationResultMetrics,
)
from tests.integration.test_experiment_create_api import SHA, URL, case
from tests.integration.test_experiment_run import (  # noqa: F401 (fixtures)
    api,
    calls,
    embedder,
    make,
    rows,
    variant,
)

CASES = [
    case("c1", evidence_anchors=[{"document_sha256": SHA, "page": 1}]),
    case(
        "c2",
        modality="table",
        evidence_anchors=[{"document_sha256": SHA, "page": 2}],
    ),
    case("c3", answerable=False, evidence_anchors=[]),
]


def aligned(api, env, variant, cases=CASES, **changes) -> str:
    """The document of version v0 gets the anchors' checksum, then the experiment is made and run."""
    write_with_retry(
        lambda s: s.execute(
            update(Document).where(Document.id == str(UUID(int=0))).values(checksum=SHA)
        )
    )
    experiment_id = make(api, env, variant, cases=cases, **changes)
    run_experiment_task(experiment_id)
    return experiment_id


def aggregate(api, experiment_id: str, query: str = "") -> dict:
    r = api.get(f"{URL}/{experiment_id}/results?view=aggregate{query}")
    assert r.status_code == 200, r.text
    return r.json()


def expected(experiment_id: str, variant_id: str) -> dict:
    """The metrics of one variant from raw rows with plain arithmetic: pages of the chunks vs the anchor page."""
    anchors = {c["case_id"]: c["evidence_anchors"] for c in CASES}
    with session_scope() as s:
        pages = {c.id: c.pages for c in s.scalars(select(Chunk))}
    per_rep: dict[int, dict] = {}
    for r in rows(experiment_id):
        if r.experiment_variant_id != variant_id:
            continue
        rep = per_rep.setdefault(
            r.repetition, {"recall1": [], "recall3": [], "rr": [], "ms": [], "v": 0, "t": 0}
        )  # fmt: skip
        rep["ms"].append(r.total_ms)
        rep["v"] += len(r.citations["valid"])
        rep["t"] += len(r.citations["valid"]) + len(r.citations["invalid"])
        if not anchors[r.case_id]:
            continue
        page = anchors[r.case_id][0]["page"]
        ranks = [c["rank"] for c in r.candidates if page in pages[c["chunk_id"]]]
        rep["recall1"].append(float(1 in ranks))
        rep["recall3"].append(float(any(k <= 3 for k in ranks)))
        rep["rr"].append(1 / min(ranks) if ranks else 0.0)
    reps = list(per_rep.values())
    return {
        "recall1": mean(mean(r["recall1"]) for r in reps),
        "recall3": mean(mean(r["recall3"]) for r in reps),
        "mrr": mean(mean(r["rr"]) for r in reps),
        "p50": mean(percentile(r["ms"], 0.5) for r in reps),
        "validity": [r["v"] / r["t"] if r["t"] else None for r in reps],
    }


def test_aggregate_matches_independent_recomputation(api, env, variant, calls):
    """AC1/AC3: Recall@K, MRR, citation validity, failure rate and latency equal a recomputation from the raw result rows; the view flags a fake provider."""
    experiment_id = aligned(api, env, variant)
    body = aggregate(api, experiment_id)
    assert body["experiment_id"] == experiment_id and len(body["variants"]) == 2
    assert (
        body["fake_provider"] is True
    )  # the page banner reads this under RAG_FAKE_AI, same rule as the export
    for v in body["variants"]:
        want, m = expected(experiment_id, v["variant_id"]), v["metrics"]
        assert m["recall_at_k"]["1"]["value"] == pytest.approx(want["recall1"])
        assert m["recall_at_k"]["3"]["value"] == pytest.approx(want["recall3"])
        assert m["mrr"]["value"] == pytest.approx(want["mrr"])
        assert m["latency_p50"]["value"] == pytest.approx(want["p50"])
        assert m["failure_rate"]["value"] == 0 and m["failure_rate"]["denominator"] == 6
        got = m["citation_validity"]["value"]
        values = [x for x in want["validity"] if x is not None]
        assert got == (pytest.approx(mean(values)) if values else None)
        assert v["counts"] == {"planned": 6, "succeeded": 6, "failed": 0, "not_run": 0}
        assert v["blind_label"] in ("Variant A", "Variant B")
        assert set(v["config_hashes"]) == {
            "ingestion",
            "retrieval",
            "generation",
            "judge",
        }
        assert v["diagnostic"] is False and v["k_primary"] == 8


def test_metrics_rows_idempotent(api, env, variant, calls):
    """Two aggregate calls leave one metrics row per succeeded result and an unchanged computed_at."""
    experiment_id = aligned(api, env, variant)

    def stored():
        with session_scope() as s:
            return {
                m.result_id: m.computed_at
                for m in s.scalars(select(EvaluationResultMetrics))
            }

    first = aggregate(api, experiment_id)
    before = stored()
    assert len(before) == 12
    assert aggregate(api, experiment_id) == first and stored() == before


def test_failed_rows_in_failure_rate_only(api, env, variant, calls):
    """AC3: a failed row raises the failure rate, enters no other metric and stays out of the metrics table."""
    cases = [*CASES[:2], case("c4", question=f"Broken {FAIL_MARKER}")]
    experiment_id = aligned(api, env, variant, cases=cases)
    v = aggregate(api, experiment_id)["variants"][0]
    assert v["counts"] == {"planned": 6, "succeeded": 4, "failed": 2, "not_run": 0}
    rate = v["metrics"]["failure_rate"]
    assert (rate["value"], rate["denominator"]) == (pytest.approx(1 / 3), 6)
    assert v["metrics"]["recall_at_k"]["3"]["n"] == 4
    with session_scope() as s:
        assert len(list(s.scalars(select(EvaluationResultMetrics)))) == 8


def test_queued_rows_are_not_run(api, env, variant, calls):
    """AC3: pending rows count as not_run, not as failures, and leave the failure rate unavailable."""
    v = aggregate(api, make(api, env, variant, cases=CASES))["variants"][0]
    assert v["counts"] == {"planned": 6, "succeeded": 0, "failed": 0, "not_run": 6}
    assert v["metrics"]["failure_rate"]["value"] is None
    assert v["metrics"]["failure_rate"]["not_run"] == 6


def test_filter_by_modality_changes_n(api, env, variant, calls):
    """AC11: a modality filter aggregates only those cases, sort orders the variants, an unknown sort is 422."""
    experiment_id = aligned(api, env, variant)
    v = aggregate(api, experiment_id, "&modality=table")["variants"][0]
    assert v["metrics"]["recall_at_k"]["3"]["n"] == 2 and v["counts"]["planned"] == 2
    assert aggregate(api, experiment_id, "&modality=table")["filters"] == {
        "modality": "table"
    }
    ordered = aggregate(api, experiment_id, "&sort=mrr&order=desc")["variants"]
    values = [x["metrics"]["mrr"]["value"] for x in ordered]
    assert values == sorted(values, reverse=True)
    assert (
        api.get(f"{URL}/{experiment_id}/results?view=aggregate&sort=best").status_code
        == 422
    )
    assert (
        api.get(
            f"{URL}/{experiment_id}/results?view=aggregate&modality=video"
        ).status_code
        == 422
    )
    assert api.get(f"{URL}/nope/results?view=aggregate").status_code == 404


def test_filter_without_answerable_cases_is_unavailable(api, env, variant, calls):
    """AC4: retrieval metrics over only unanswerable cases are null with no_applicable_cases, never zero."""
    experiment_id = aligned(api, env, variant)
    m = aggregate(api, experiment_id, "&answerable=false")["variants"][0]["metrics"]
    for metric in (m["recall_at_k"]["3"], m["mrr"], m["evidence_accuracy"]):
        assert (
            metric["value"] is None
            and metric["unavailable_reason"] == "no_applicable_cases"
        )
    assert m["correct_abstention"]["value"] is not None


def test_chunk_deleted_after_run(api, env, variant, calls):
    """History survives a purge: persisted rows keep their values, and rows first computed after it are chunk_unavailable."""
    experiment_id = aligned(api, env, variant)
    before = aggregate(api, experiment_id)
    cited = {c["chunk_id"] for r in rows(experiment_id) for c in r.candidates}
    write_with_retry(lambda s: s.execute(delete(Chunk).where(Chunk.id.in_(cited))))
    assert aggregate(api, experiment_id) == before
    write_with_retry(lambda s: s.execute(delete(EvaluationResultMetrics)))
    m = aggregate(api, experiment_id)["variants"][0]["metrics"]
    assert m["recall_at_k"]["3"]["value"] is None
    assert m["recall_at_k"]["3"]["unavailable_reason"] == "chunk_unavailable"
    assert m["recall_at_k"]["3"]["n_unavailable"] == 4


def test_missing_pricing_is_unavailable_not_zero(api, env, variant, calls):
    """AC5: one unpriced row makes the query cost null with rows_missing_cost; ingestion cost is its own field."""
    experiment_id = aligned(api, env, variant)
    variant_id = rows(experiment_id)[0].experiment_variant_id

    def price(s):
        s.execute(update(EvaluationResult).values(cost_usd="0.25"))
        first = s.scalars(
            select(EvaluationResult).where(
                EvaluationResult.experiment_variant_id == variant_id
            )
        ).first()
        first.cost_usd = None

    write_with_retry(price)
    by_id = {v["variant_id"]: v for v in aggregate(api, experiment_id)["variants"]}
    cost = by_id[variant_id]["metrics"]["cost"]
    assert (
        cost["query"]["value"] is None
        and cost["query"]["unavailable_reason"] == "rows_missing_cost"
    )
    other = next(v for k, v in by_id.items() if k != variant_id)["metrics"]["cost"]
    assert other["query"]["value"] == pytest.approx(0.25 * 6)
    assert "ingestion" in cost and cost["ingestion"] is not other["query"]
    assert cost["ingestion"]["value"] != other["query"]["value"]


def test_one_repetition_has_no_variability(api, env, variant, calls):
    """AC6: a single repetition reports variability unavailable, not a zero spread."""
    experiment_id = aligned(api, env, variant, repetitions=1)
    m = aggregate(api, experiment_id)["variants"][0]["metrics"]["mrr"]
    assert m["variability"] == "unavailable" and "std" not in m


def test_two_repetitions_report_min_max_std(api, env, variant, calls):
    """AC6: two repetitions report min, max and the sample standard deviation."""
    experiment_id = aligned(api, env, variant)
    m = aggregate(api, experiment_id)["variants"][0]["metrics"]["latency_p50"]
    assert {"min", "max", "std"} <= set(m) and m["min"] <= m["value"] <= m["max"]


def test_empty_experiment_all_unavailable(api, env, variant, calls):
    """No fabricated metrics: an experiment without result rows has null values everywhere and no constants."""
    experiment_id = make(api, env, variant, cases=CASES, run=False)
    for v in aggregate(api, experiment_id)["variants"]:
        flat = [
            *v["metrics"]["recall_at_k"].values(),
            *v["metrics"]["tokens"].values(),
            *v["metrics"]["cost"].values(),
            *v["metrics"]["judge"].values(),
            *(
                v["metrics"][k]
                for k in ("mrr", "citation_validity", "evidence_accuracy", "failure_rate", "latency_p50", "latency_p95")
            ),
        ]  # fmt: skip
        assert all(m["value"] is None and m["unavailable_reason"] for m in flat)
        assert v["counts"]["succeeded"] == 0


def test_case_grid_pages_and_filters(api, env, variant, calls):
    """The cases view lists one row per case with a cell per variant, filtered and paged."""
    experiment_id = aligned(api, env, variant)
    r = api.get(f"{URL}/{experiment_id}/results?view=cases&page_size=2")
    body = r.json()
    assert (body["total"], len(body["items"])) == (3, 2)
    first = body["items"][0]
    assert first["case_id"] == "c1" and len(first["cells"]) == 2
    assert (
        first["cells"][0]["repetitions_succeeded"] == 2
        and first["cells"][0]["failed"] == 0
    )
    table = api.get(f"{URL}/{experiment_id}/results?view=cases&modality=table").json()
    assert [i["case_id"] for i in table["items"]] == ["c2"]


def test_case_drilldown_shape(api, env, variant, calls):
    """AC12: a case lists per variant and repetition the answer, flagged candidates, citations, judgments, ids and blind labels."""
    experiment_id = aligned(api, env, variant)
    r = api.get(f"{URL}/{experiment_id}/results/cases/c1")
    assert r.status_code == 200, r.text
    body = r.json()
    assert (
        body["case"]["question"] == "Question c1?" and body["case"]["evidence_anchors"]
    )
    assert len(body["variants"]) == 2
    v = body["variants"][0]
    assert v["blind_label"].startswith("Variant ") and v["label"]
    rep = v["repetitions"][0]
    assert rep["status"] == "succeeded" and rep["answer"] and rep["judgments"] == []
    assert v["snapshot_ids"]["generation"] and rep["prompt_hashes"]
    assert rep["candidates"] and {"rank", "chunk_id", "hit"} <= set(
        rep["candidates"][0]
    )
    hits = {c["chunk_id"] for c in rep["candidates"] if c["hit"]}
    assert hits == {
        h["chunk_id"] for h in rep["metrics"]["candidate_hits"] if h["covers"]
    }
    assert (
        rep["citations"] == []
    )  # the fake model cites nothing: store one valid and one unknown id
    stored = next(r for r in rows(experiment_id) if r.case_id == "c1" and r.id)
    source = stored.selected_sources[0]
    write_with_retry(
        lambda s: s.execute(
            update(EvaluationResult)
            .where(EvaluationResult.id == stored.id)
            .values(
                citations={
                    "valid": {source["source_id"]: [[0, 4]]},
                    "invalid": [{"source_id": "S99", "code": "unknown_source_id", "marker_spans": [[5, 9]]}],
                }
            )
        )
    )  # fmt: skip
    body = api.get(f"{URL}/{experiment_id}/results/cases/c1").json()
    got = next(r for v in body["variants"] for r in v["repetitions"] if r["citations"])[
        "citations"
    ]
    assert got[0]["document_id"]
    assert (got[0]["valid"], got[0]["chunk_id"], got[0]["pages"]) == (
        True,
        source["chunk_id"],
        source["pages"],
    )
    assert got[0]["bbox_frac"] is None  # the fixture chunks cite no source elements
    assert got[1] == {
        "valid": False,
        "source_id": "S99",
        "code": "unknown_source_id",
        "marker_spans": [[5, 9]],
    }
    assert api.get(f"{URL}/{experiment_id}/results/cases/nope").status_code == 404
