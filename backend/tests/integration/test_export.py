# ruff: noqa: F811
"""Exports and the Overview feed over a fake-provider experiment: hashes, denominators, banner, formula guard."""

import csv
import json
import re
from io import StringIO

from sqlalchemy import update

from app.db import write_with_retry
from app.models import EvaluationResult
from tests.integration.test_evaluation_results import aggregate, aligned
from tests.integration.test_experiment_create_api import URL
from tests.integration.test_experiment_run import (  # noqa: F401 (fixtures)
    api,
    calls,
    embedder,
    variant,
)


def fetch(api, experiment_id: str, fmt: str, level: str = "aggregate"):
    return api.get(f"{URL}/{experiment_id}/export?format={fmt}&level={level}")


def test_exports_carry_hashes_denominators_and_fake_banner(api, env, variant, calls):
    """AC13: csv, json and markdown each hold the dataset hash, every config hash, the git revision, n, denominators and the fake marker."""
    experiment_id = aligned(api, env, variant)
    body = aggregate(api, experiment_id)
    hashes = [body["dataset_hash"]] + [
        h for v in body["variants"] for h in v["config_hashes"].values()
    ]
    docs = {f: fetch(api, experiment_id, f) for f in ("csv", "json", "markdown")}
    for r in docs.values():
        assert r.status_code == 200
        assert "attachment; filename=" in r.headers["content-disposition"]
        assert all(h in r.text for h in hashes)
    exported = json.loads(docs["json"].text)
    assert exported["fake_provider"] is True
    git = exported["manifest"]["git_revision"]
    assert git in docs["csv"].text and git in docs["markdown"].text
    assert exported["manifest"]["dataset_hash"] == body["dataset_hash"]
    mrr = exported["variants"][0]["metrics"]["mrr"]
    assert mrr["n"] and mrr["denominator"] and mrr["kind"] == "deterministic"
    assert exported["judge"]["executed"] is False and exported["limitations"]
    faith = exported["variants"][0]["metrics"]["judge"]["faithfulness"]
    assert "images are not sent" in faith["limitation"]
    rows = list(csv.DictReader(StringIO(docs["csv"].text)))
    assert {r["fake_provider"] for r in rows} == {"True"} and len(rows) == 2
    assert rows[0]["mrr_n"] and rows[0]["mrr_denominator"]
    assert rows[0]["judge.correctness_unavailable_reason"] == "judge_not_run"
    assert "Fake provider" in docs["markdown"].text
    assert "unavailable (judge_not_run)" in docs["markdown"].text


def test_markdown_has_no_ranking_words(api, env, variant, calls):
    """The report never ranks or declares a winner."""
    experiment_id = aligned(api, env, variant)
    text = fetch(api, experiment_id, "markdown").text
    assert not re.search(r"winner|best|significant", text, re.IGNORECASE)


def test_cases_csv_prefixes_formula_answers(api, env, variant, calls):
    """A stored answer that starts with `=` is exported with a leading apostrophe."""
    experiment_id = aligned(api, env, variant)
    write_with_retry(
        lambda s: s.execute(
            update(EvaluationResult)
            .where(EvaluationResult.experiment_id == experiment_id)
            .values(answer="=HYPERLINK(1)")
        )
    )
    rows = list(
        csv.DictReader(StringIO(fetch(api, experiment_id, "csv", "cases").text))
    )
    assert {r["answer"] for r in rows if r["status"] == "succeeded"} == {
        "'=HYPERLINK(1)"
    }
    cases_json = json.loads(fetch(api, experiment_id, "json", "cases").text)["cases"]
    assert len(cases_json) == len(rows)


def test_export_rejects_unknown_format(api, env, variant, calls):
    """An unknown format is a 422."""
    experiment_id = aligned(api, env, variant)
    assert fetch(api, experiment_id, "xls").status_code == 422
    assert api.get("/api/v1/experiments/nope/export?format=csv").status_code == 404
