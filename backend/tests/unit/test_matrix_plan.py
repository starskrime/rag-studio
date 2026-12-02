"""Ingestion matrix: the reuse decision, and the idempotency key of a launched pair."""

from types import SimpleNamespace

from app.experiments import matrix

DVS = ["a", "b"]


def test_reuse_ready_when_one_variant_covers_every_document_version():
    """A ready variant holding all selected document versions is reused, nothing is launched."""
    assert matrix.reuse_decision(DVS, {"v1": {"a", "b"}}, set()) == (
        "reuse_ready",
        "v1",
        [],
    )


def test_partial_coverage_launches_only_the_missing_pair():
    """A variant covering one of two document versions leaves the other as a new pair."""
    assert matrix.reuse_decision(DVS, {"v1": {"a"}}, set()) == ("new", "v1", ["b"])


def test_active_run_without_a_variant_is_reuse_in_progress():
    """When every document version is covered or already running, nothing new starts."""
    assert matrix.reuse_decision(DVS, {}, {"a", "b"}) == (
        "reuse_in_progress",
        None,
        [],
    )
    assert matrix.reuse_decision(DVS, {"v1": {"a"}}, {"b"})[0] == "reuse_in_progress"


def test_launch_key_is_matrix_kb_key_document(monkeypatch):
    """The idempotency key is matrix:<kb>:<index_variant_key>:<document version>, so a double click is one run."""
    keys = []
    monkeypatch.setattr(
        matrix,
        "launch_run",
        lambda **kw: (
            keys.append(kw["idempotency_key"]) or (SimpleNamespace(id="r"), True)
        ),
    )
    plan = {
        "exceeded": [],
        "planned_runs": 1,
        "estimated_cost_usd": 0.0,
        "combinations": [
            {
                "config_version_id": "c",
                "search_text_prompt_version_id": "p",
                "index_variant_key": "k",
                "pending_document_version_ids": ["a"],
            }
        ],
    }
    body = SimpleNamespace(acknowledge_unknown_cost=False)
    assert matrix.launch_matrix("kb", body, plan)["runs"][0]["run_id"] == "r"
    assert keys == ["matrix:kb:k:a"]
