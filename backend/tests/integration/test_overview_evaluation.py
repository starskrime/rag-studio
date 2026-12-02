# ruff: noqa: F811
"""The Overview evaluation feed: empty on a fresh database, real counts and no headline for several variants."""

from app.db import session_scope
from app.experiments.read import counts
from tests.integration.test_evaluation_results import aligned
from tests.integration.test_experiment_run import (  # noqa: F401 (fixtures)
    api,
    calls,
    embedder,
    variant,
)


def test_overview_is_empty_without_experiments(api, env):
    """A fresh database returns an empty list, no placeholder."""
    assert api.get("/api/v1/evaluation/overview").json() == []


def test_overview_counts_are_real_and_multi_variant_headline_is_null(
    api, env, variant, calls
):
    """Counts equal the stored rows; a two-variant experiment has null headline values with a reason."""
    experiment_id = aligned(api, env, variant)
    (item,) = api.get("/api/v1/evaluation/overview").json()
    with session_scope() as s:
        stored = counts(s, experiment_id)
    assert item["id"] == experiment_id
    assert item["succeeded"] == stored["succeeded"] and item["failed"] == 0
    assert item["planned"] == sum(stored.values()) and item["not_run"] == 0
    assert item["judged"] == 0
    assert item["headline"] == {
        "recall_at_k": None,
        "mrr": None,
        "correctness": None,
        "unavailable_reason": "multiple_variants",
    }
