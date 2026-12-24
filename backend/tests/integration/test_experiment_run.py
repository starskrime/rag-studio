# ruff: noqa: F811
"""The experiment worker loop over real Chroma and a file DB; fake embeddings and the fake chat model, no network."""

import asyncio
import copy
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.ai import FAIL_MARKER
from app.canonical import canonical_hash
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.experiments import run as experiment_run
from app.experiments.run import cancel_experiment, run_experiment_task
from app.main import app
from app.models import (
    Conversation,
    EvaluationResult,
    EvaluationRun,
    Experiment,
    ExperimentEvent,
    IndexVariant,
    Message,
    PromptVersion,
    RetrievalRun,
    RunSnapshot,
)
from app.prompts import create_prompt, get_default_version_id
from app.prompts import save_version as save_prompt
from tests.integration.test_experiment_create_api import (
    DATASETS,
    SHA,
    URL,
    body,
    case,
)
from tests.integration.test_index_stages import FOUR, variants
from tests.integration.test_prepare_embed_stages import seed_run
from tests.integration.test_retrieval_evidence import (  # noqa: F401 (fixtures)
    embedder,
    variant,
    with_retrieval,
)
from tests.integration.test_vectors_api import paged

HOOK: list = []
CASES = [case("c1"), case("c2"), case("c3", parent_case_id="c1")]


def declare(variant_id: str) -> None:
    """Make the variant's sources the dataset's document (SHA), so the experiment validates."""

    def write(s):
        row = s.get(IndexVariant, variant_id)
        row.source_manifest = [
            {"checksum": SHA, "filename": "paper.pdf", "document_version_id": "v0"}
        ]
        row.source_manifest_hash = canonical_hash([SHA])

    write_with_retry(write)


@pytest.fixture
def api(env, sent, variant, monkeypatch):
    """The API over the real indexed variant, with the fake chat model on."""
    monkeypatch.setenv("RAG_FAKE_AI", "1")
    get_settings.cache_clear()
    declare(variant.id)
    return TestClient(app)


def make(api, env, variant, cases=CASES, factor=None, run=True, **changes) -> str:
    """Create (and, unless run=False, queue) an experiment of two variants (default: two answer prompts) over `cases`; returns its id."""
    r = api.post(
        DATASETS,
        json={
            "name": "Paper",
            "source_manifest": [{"document_sha256": SHA, "filename": "paper.pdf"}],
            "rubric": {},
            "cases": cases,
        },
    )
    assert r.status_code == 201, r.text

    def lookup(s):
        other = create_prompt(
            s, purpose="answer", name="Other", description=None, template=None
        )
        return {
            "DATASET_VERSION_ID": r.json()["version"]["id"],
            "INDEX_VARIANT_ID": variant.id,
            "CONFIG_VERSION_ID": env,
            "QUERY_REWRITE_PROMPT_VERSION_ID": get_default_version_id(
                s, "query_rewrite"
            ),
            "ANSWER_PROMPT_VERSION_ID": get_default_version_id(s, "answer"),
            "JUDGE_PROMPT_VERSION_ID": get_default_version_id(s, "eval_judge"),
            "OTHER_ANSWER_PROMPT_VERSION_ID": s.scalar(
                select(PromptVersion.id).where(PromptVersion.prompt_id == other.id)
            ),
        }

    payload = body(write_with_retry(lookup), **changes)
    if factor:
        payload["matrix"]["factors"] = factor
    created = api.post(URL, json=payload)
    assert created.status_code == 201, created.text
    experiment_id = created.json()["id"]
    if run:
        assert api.post(f"{URL}/{experiment_id}/run").status_code == 202
    return experiment_id


def rows(experiment_id: str) -> list[EvaluationResult]:
    with session_scope() as s:
        return list(
            s.scalars(
                select(EvaluationResult)
                .where(EvaluationResult.experiment_id == experiment_id)
                .order_by(EvaluationResult.id)
            )
        )


def statuses(experiment_id: str) -> Counter:
    return Counter(r.status for r in rows(experiment_id))


def experiment_status(experiment_id: str) -> str:
    with session_scope() as s:
        return s.get(Experiment, experiment_id).status


def count(model) -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(model))


@pytest.fixture
def calls(monkeypatch):
    """Every answer generation of the worker, recorded by question; `hook` runs first on each call."""
    seen = []
    HOOK.clear()
    real = experiment_run.generate_answer

    async def counting(**kwargs):
        seen.append(kwargs["question"])
        if HOOK:
            HOOK[0]()
        return await real(**kwargs)

    monkeypatch.setattr(experiment_run, "generate_answer", counting)
    return seen


def test_full_run_two_variants_two_reps(api, env, variant, calls):
    """AC10: every variant and repetition answers the same ordered cases, no conversation or message rows are written, retrieval runs carry no message, and the experiment completes."""
    experiment_id = make(api, env, variant)
    before = (count(Conversation), count(Message))
    run_experiment_task(experiment_id)
    assert experiment_status(experiment_id) == "completed"
    done = rows(experiment_id)
    assert len(done) == 12 and {r.status for r in done} == {"succeeded"}
    groups: dict[tuple, list[str]] = {}
    for r in done:
        groups.setdefault((r.experiment_variant_id, r.repetition), []).append(r.case_id)
    assert len(groups) == 4
    assert {tuple(sorted(g)) for g in groups.values()} == {("c1", "c2", "c3")}
    assert (count(Conversation), count(Message)) == before
    with session_scope() as s:
        manifest = s.get(Experiment, experiment_id).manifest
        runs = list(s.scalars(select(RetrievalRun)))
    assert len(runs) == 12 and {r.message_id for r in runs} == {None}
    hashes = {
        (v["retrieval"]["query_rewrite_prompt"]["hash"], v["generation"]["answer_prompt"]["hash"])
        for v in manifest["variants"]
    }  # fmt: skip
    assert {
        (r.trace_ref["prompt_hashes"]["query_rewrite"], r.trace_ref["prompt_hashes"]["answer"])
        for r in done
    } == hashes  # fmt: skip
    assert len(calls) == 12 and all(r.usage["llm_calls"] == 1 for r in done)
    assert all(r.finished_at and r.total_ms is not None for r in done)
    with session_scope() as s:
        events = Counter(s.scalars(select(ExperimentEvent.event_type)))
        assert {r.status for r in s.scalars(select(EvaluationRun))} == {"completed"}
    assert events["case_completed"] == 12 and events["completed"] == 1


def test_model_refusal_is_stored_as_refused(api, env, variant, calls):
    """A refused case succeeds with the fixed text, no citation and the refused flag that the abstention metric reads."""
    cases = [case("c1", question="Unknown [fake-refuse]")]
    experiment_id = make(api, env, variant, cases=cases, repetitions=1)
    run_experiment_task(experiment_id)
    for r in rows(experiment_id):
        assert (r.status, r.answer) == ("succeeded", experiment_run.ABSTAIN_TEXT)
        assert r.citations == {"valid": {}, "invalid": [], "refused": True}


def test_followup_history_and_parent_failed(api, env, variant, calls):
    """AC11: a follow-up sees its ancestors' question and answer of the same variant and repetition, and a child of a failed parent is parent_failed without any model call."""
    cases = [
        case("c1"),
        case("c2", parent_case_id="c1"),
        case("c3", parent_case_id="c2"),
        case("c4", question=f"Broken {FAIL_MARKER}"),
        case("c5", parent_case_id="c4"),
    ]
    experiment_id = make(api, env, variant, cases=cases, repetitions=1)
    run_experiment_task(experiment_id)
    by = {}
    for r in rows(experiment_id):
        by.setdefault(r.experiment_variant_id, {})[r.case_id] = r
    assert len(by) == 2
    for group in by.values():
        assert group["c1"].history_sent == []
        c1, c2 = group["c1"], group["c2"]
        assert c2.history_sent == [
            {"role": "user", "content": c1.question_sent},
            {"role": "assistant", "content": c1.answer},
        ]
        assert [m["role"] for m in group["c3"].history_sent] == [
            "user",
            "assistant",
        ] * 2
        assert group["c4"].error_code == "row_failed"
        assert (group["c5"].status, group["c5"].error_code) == (
            "failed",
            "parent_failed",
        )
    assert not any("Question c5" in q for q in calls) and len(calls) == 2 * 4


def failing_cases() -> list[dict]:
    return [case(f"c{n}", question=f"Broken {n} {FAIL_MARKER}") for n in range(3)] + [
        case("ok1"),
        case("ok2"),
    ]


def test_failures_do_not_count_as_succeeded(api, env, variant, calls):
    """AC12: failed rows keep their error code and message, are never succeeded, and the experiment ends completed_with_failures."""
    experiment_id = make(api, env, variant, cases=failing_cases(), repetitions=1)
    run_experiment_task(experiment_id)
    assert experiment_status(experiment_id) == "completed_with_failures"
    assert statuses(experiment_id) == {"succeeded": 4, "failed": 6}
    for r in rows(experiment_id):
        assert (r.status == "failed") == (r.error_code is not None)
        if r.status == "failed":
            assert r.error_code == "row_failed" and r.error_message and r.answer is None


def test_retry_failed_only(api, env, variant, calls):
    """AC13: a retry runs only the failed rows, keeps succeeded ones at attempt 1, and records both attempts of the others without adding rows."""
    experiment_id = make(api, env, variant, cases=failing_cases(), repetitions=1)
    run_experiment_task(experiment_id)
    first = {
        r.id: r.finished_at for r in rows(experiment_id) if r.status == "succeeded"
    }
    calls.clear()
    assert api.post(f"{URL}/{experiment_id}/run?retry_failed=true").status_code == 202
    run_experiment_task(experiment_id)
    assert len(calls) == 6 and len(rows(experiment_id)) == 10
    for r in rows(experiment_id):
        if r.status == "succeeded":
            assert (r.attempt, r.finished_at) == (1, first[r.id])
        else:
            assert (r.attempt, len(r.attempts)) == (2, 2)
    assert experiment_status(experiment_id) == "completed_with_failures"


def test_two_loops_on_one_experiment_end_it_once(api, env, variant, calls):
    """A duplicate loop (double Run, redelivery) adds no rows and writes one correct terminal status and one end event."""
    experiment_id = make(api, env, variant, case_concurrency=2)

    async def both():
        await asyncio.gather(
            experiment_run.run_loop(experiment_id),
            experiment_run.run_loop(experiment_id),
        )

    asyncio.run(both())
    done = statuses(experiment_id)
    # A follow-up the duplicate reached before its parent finished is stored as a failed row (parent_failed), so the status follows the rows.
    expected = "completed_with_failures" if done["failed"] else "completed"
    assert experiment_status(experiment_id) == expected
    assert len(rows(experiment_id)) == 12 and not (done["pending"] or done["running"])
    assert len(calls) == done["succeeded"]
    with session_scope() as s:
        ended = s.scalar(
            select(func.count()).where(
                ExperimentEvent.experiment_id == experiment_id,
                ExperimentEvent.event_type == "completed",
            )
        )
    assert ended == 1


def test_cancel_mid_run_then_retry(api, env, variant, calls):
    """AC14: after a cancel no new row starts, in-flight rows finish, open rows become cancelled, and a retry runs only those."""
    experiment_id = make(api, env, variant, case_concurrency=2)
    HOOK.append(lambda: cancel_experiment(experiment_id) if len(calls) == 1 else None)
    run_experiment_task(experiment_id)
    done = statuses(experiment_id)
    assert experiment_status(experiment_id) == "cancelled"
    assert 0 < done["succeeded"] <= 2 and done["succeeded"] + done["cancelled"] == 12
    assert len(calls) == done["succeeded"] and not done["pending"]
    HOOK.clear()
    assert api.post(f"{URL}/{experiment_id}/run?retry_failed=true").status_code == 202
    run_experiment_task(experiment_id)
    assert experiment_status(experiment_id) == "completed"
    assert len(calls) == 12 and statuses(experiment_id) == {"succeeded": 12}
    assert {r.attempt for r in rows(experiment_id)} == {1}


def test_budget_stop_leaves_pending(api, env, variant, calls):
    """AC15: once max_llm_calls is spent the loop stops dispatching, leaves the rest pending, and emits budget_stopped."""
    experiment_id = make(api, env, variant, max_llm_calls=3, case_concurrency=1)
    run_experiment_task(experiment_id)
    assert experiment_status(experiment_id) == "budget_stopped"
    done = statuses(experiment_id)
    assert done["succeeded"] == 3 and done["pending"] == 9 and len(calls) == 3
    with session_scope() as s:
        event = s.scalar(
            select(ExperimentEvent).where(
                ExperimentEvent.event_type == "budget_stopped"
            )
        )
    assert (
        event.payload["reason"] == "max_llm_calls" and event.payload["llm_calls"] == 3
    )


def test_missing_collection_fails_only_that_variant(api, env, variant, calls):
    """AC17: a variant whose collection is gone fails its rows as index_unavailable while the other variant still answers."""

    def clone(s):
        row = s.get(IndexVariant, variant.id)
        columns = {c.key: getattr(row, c.key) for c in IndexVariant.__table__.columns}
        s.add(
            IndexVariant(
                **{
                    **columns,
                    "id": "gone",
                    "index_variant_key": "gone",
                    "revision": 99,
                    "collection_name": "idx_gone",
                    "created_by_run_id": None,
                }
            )
        )
        return "gone"

    gone = write_with_retry(clone)
    experiment_id = make(
        api, env, variant, factor={"index_variant_id": [gone]}, repetitions=1
    )
    run_experiment_task(experiment_id)
    with session_scope() as s:
        out = {
            r.experiment_variant_id: r
            for r in s.scalars(
                select(EvaluationResult).where(EvaluationResult.case_id == "c1")
            )
        }
        by_index = {
            v.id: v.index_variant_id
            for v in s.scalars(select(experiment_run.ExperimentVariant))
        }
    assert {by_index[k]: (r.status, r.error_code) for k, r in out.items()} == {
        variant.id: ("succeeded", None),
        gone: ("failed", "index_unavailable"),
    }
    assert experiment_status(experiment_id) == "completed_with_failures"


def test_old_variant_queryable_after_new_ingestion(
    api, env, variant, calls, monkeypatch
):
    """A new ingestion for the same knowledge base leaves the experiment's index variant untouched and answerable."""
    experiment_id = make(api, env, variant, repetitions=1)
    seed_run(
        env,
        [paged(i + 100) for i in range(5)],
        monkeypatch,
        key="k2",
        version="v1",
        stages=FOUR,
    )
    assert len(variants()) == 2
    with session_scope() as s:
        old = s.get(IndexVariant, variant.id)
        assert (old.status, old.collection_name) == ("ready", variant.collection_name)
    run_experiment_task(experiment_id)
    assert statuses(experiment_id) == {"succeeded": 6}


def test_worker_input_ignores_current_settings(api, env, variant, calls):
    """Mandatory: editing the answer prompt and saving a config revision after create changes nothing the worker reads or records."""
    experiment_id = make(api, env, variant, repetitions=1)
    with session_scope() as s:
        experiment = s.get(Experiment, experiment_id)
        manifest = copy.deepcopy(experiment.manifest)
        stored = {v["retrieval"]["snapshot_id"] for v in manifest["variants"]}
        version_id = manifest["variants"][0]["generation"]["answer_prompt"][
            "version_id"
        ]
        prompt_id = s.get(PromptVersion, version_id).prompt_id

    def edit(s):
        template = dict(s.get(PromptVersion, version_id).template)
        template["system"] += " edited after create"
        save_prompt(
            s, prompt_id, template=template, restore_from_version_id=None,
            parent_id=version_id, note=None, expected_latest_id=version_id,
        )  # fmt: skip

    write_with_retry(edit)
    with_retrieval(env, top_k=3)
    run_experiment_task(experiment_id)
    with session_scope() as s:
        used = {r.retrieval_snapshot_id for r in s.scalars(select(RetrievalRun))}
        trace = {
            r.trace_ref["prompt_hashes"]["answer"]
            for r in s.scalars(select(EvaluationResult))
        }
        assert s.scalar(select(func.count()).select_from(RunSnapshot)) > 0
    assert used == stored
    assert trace == {
        v["generation"]["answer_prompt"]["hash"] for v in manifest["variants"]
    }
    source = Path(experiment_run.__file__).read_text()
    assert "latest_default_version" not in source and "resolve_effective" not in source


def test_task_redelivery_reclaims_stale_row(api, env, variant, calls):
    """Failure recovery: a loop killed mid-run leaves a running row; a redelivery reclaims it as worker_lost, adds no rows, and does nothing after the end."""

    class Killed(BaseException):
        """Stands in for a SIGKILL: nothing in the loop catches it."""

    experiment_id = make(api, env, variant, repetitions=1, case_concurrency=1)

    def kill():
        if (
            len(calls) >= 3
        ):  # the dispatcher keeps going after one task dies here; a real kill stops everything
            raise Killed

    HOOK.append(kill)
    with pytest.raises(Killed):
        run_experiment_task(experiment_id)
    assert experiment_status(experiment_id) == "running"
    stranded = statuses(experiment_id)["running"]
    assert stranded >= 1 and statuses(experiment_id)["succeeded"] == 2
    old = datetime.now(UTC) - timedelta(
        seconds=get_settings().experiment_case_timeout_s + 5
    )
    write_with_retry(
        lambda s: s.execute(
            update(EvaluationResult)
            .where(EvaluationResult.status == "running")
            .values(started_at=old)
        )
    )
    HOOK.clear()
    run_experiment_task(experiment_id)
    done = rows(experiment_id)
    assert len(done) == 6 and {r.status for r in done} == {"succeeded"}
    lost = [r for r in done if r.attempt == 2]
    assert len(lost) == stranded and lost[0].attempts[0]["error_code"] == "worker_lost"
    calls.clear()
    run_experiment_task(experiment_id)
    assert not calls and experiment_status(experiment_id) == "completed"
    with session_scope() as s:
        duplicates = s.execute(
            select(EvaluationResult.experiment_variant_id)
            .group_by(
                EvaluationResult.experiment_variant_id,
                EvaluationResult.repetition,
                EvaluationResult.case_id,
            )
            .having(func.count() > 1)
        ).all()
    assert duplicates == []


def test_redelivery_after_cancel_does_nothing(api, env, variant, calls):
    """A task delivered again after a cancelled end returns without work and without changing the status."""
    experiment_id = make(api, env, variant)
    cancel_experiment(experiment_id)
    run_experiment_task(experiment_id)
    assert experiment_status(experiment_id) == "cancelled" and not calls
    assert statuses(experiment_id) == {"cancelled": 12}
    run_experiment_task(experiment_id)
    assert experiment_status(experiment_id) == "cancelled"
