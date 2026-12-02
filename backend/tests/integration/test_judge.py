# ruff: noqa: F811
"""The blinded LLM judge, its task, budget stop and human reviews over real Chroma, a file DB and the fake chat model."""

from hashlib import sha256
from itertools import pairwise

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DBAPIError

from app.ai import FakeChatModel
from app.db import session_scope, write_with_retry
from app.evaluation.judge import run_judge_task
from app.models import (
    Chunk,
    EvaluationJudgment,
    EvaluationResult,
    Experiment,
    ExperimentVariant,
)
from app.worker import celery_app
from tests.integration.test_evaluation_results import aggregate, aligned
from tests.integration.test_experiment_create_api import URL, case, priced
from tests.integration.test_experiment_run import (  # noqa: F401 (fixtures)
    api,
    calls,
    embedder,
    make,
    rows,
    variant,
)

CRITERIA = ["Mentions a.", "Mentions b."]
CASES = [
    case("c1", answer_criteria=CRITERIA),
    case("c2", answer_criteria=CRITERIA),
    case("c3", answer_criteria=CRITERIA),
]


def judgments(experiment_id: str) -> list[EvaluationJudgment]:
    with session_scope() as s:
        return list(
            s.scalars(
                select(EvaluationJudgment)
                .join(
                    EvaluationResult,
                    EvaluationResult.id == EvaluationJudgment.result_id,
                )
                .where(EvaluationResult.experiment_id == experiment_id)
                .order_by(EvaluationJudgment.id)
            )
        )


def judge(api, experiment_id: str, code: int = 202) -> dict:
    r = api.post(f"{URL}/{experiment_id}/judge")
    assert r.status_code == code, r.text
    if code == 202:
        run_judge_task(experiment_id)
    return r.json()


@pytest.fixture
def seen(monkeypatch):
    """Every message list the fake chat model receives for the judge schema, in call order."""
    recorded = []
    real = FakeChatModel._generate

    def record(self, messages, *args, **kwargs):
        if (
            "tools" in kwargs
            and kwargs["tools"][0]["function"]["name"] == "JudgeResult"
        ):
            recorded.append(messages)
        return real(self, messages, *args, **kwargs)

    monkeypatch.setattr(FakeChatModel, "_generate", record)
    return recorded


def test_judge_creates_one_blinded_judgment_per_succeeded_result(
    api, env, variant, calls, seen
):
    """AC7: one judgment per succeeded result with the judge snapshot's prompt version, model, usage and output."""
    experiment_id = aligned(api, env, variant, cases=CASES)
    body = judge(api, experiment_id)
    assert body["planned"] == 12 and body["pending"] == 12
    found = judgments(experiment_id)
    assert len(found) == 12 and len(seen) == 12
    with session_scope() as s:
        experiment = s.get(Experiment, experiment_id)
        prompt = experiment.manifest["judge"]["prompt"]["version_id"]
        snapshots = {v.judge_snapshot_id for v in s.scalars(select(ExperimentVariant))}
    assert {j.judge_snapshot_id for j in found} == snapshots and len(snapshots) == 1
    for j in found:
        assert j.status == "succeeded" and j.prompt_version_id == prompt
        assert j.returned_model.startswith("fake-") and j.usage["total_tokens"] == 18
        assert j.latency_ms is not None and len(j.output["parsed"]["criteria_met"]) == 2
    assert aggregate(api, experiment_id)["judge"]["succeeded"] == 12


def test_judge_twice_creates_no_duplicates(api, env, variant, calls, seen):
    """The second call answers 200 with nothing pending and the model is not called again."""
    experiment_id = aligned(api, env, variant, cases=CASES)
    judge(api, experiment_id)
    before = len(seen)
    again = judge(api, experiment_id, 200)
    assert again["pending"] == 0 and len(judgments(experiment_id)) == 12
    assert len(seen) == before


def test_judge_while_running_queues_nothing_and_keeps_the_rows(
    api, env, variant, calls, monkeypatch
):
    """A second POST during a run answers 200, queues no task and leaves the running rows to the first task."""
    experiment_id = aligned(api, env, variant, cases=CASES[:1])
    api.post(
        f"{URL}/{experiment_id}/judge"
    )  # creates the pending rows; its task is never run here
    first = judgments(experiment_id)[0].id
    write_with_retry(
        lambda s: s.execute(
            text("UPDATE evaluation_judgments SET status = 'running' WHERE id = :i"),
            {"i": first},
        )
    )
    sent = []
    monkeypatch.setattr(celery_app, "send_task", lambda *a, **k: sent.append(a))
    assert api.post(f"{URL}/{experiment_id}/judge").status_code == 200
    assert (
        not sent
        and {j.id: j.status for j in judgments(experiment_id)}[first] == "running"
    )


def test_judge_inputs_are_blind_and_shuffled(api, env, variant, calls, seen):
    """AC8: no message names a variant, hash or model, and the call order is the seeded shuffle that interleaves variants."""
    experiment_id = aligned(api, env, variant, cases=CASES)
    judge(api, experiment_id)
    with session_scope() as s:
        variants = list(s.scalars(select(ExperimentVariant)))
        manifest = s.get(Experiment, experiment_id).manifest
    forbidden = [
        *(v.label for v in variants),
        *(v.id for v in variants),
        manifest["judge"]["hash"],
        manifest["judge"]["model"],
        *(m["generation"]["hash"] for m in manifest["variants"]),
        *(m["retrieval"]["hash"] for m in manifest["variants"]),
    ]
    for messages in seen:
        joined = "\n".join(str(m.content) for m in messages)
        assert not [f for f in forbidden if f and f in joined]
    found = judgments(experiment_id)
    by_result = {j.result_id: j for j in found}
    order = sorted(
        by_result, key=lambda r: sha256(f"{experiment_id}|{r}".encode()).digest()
    )
    rows_by_id = {r.id: r for r in rows(experiment_id)}
    variant_order = [rows_by_id[r].experiment_variant_id for r in order]
    assert any(a != b for a, b in pairwise(variant_order))
    # the first judged answer text is the first in the shuffle
    first = "\n".join(str(m.content) for m in seen[0])
    assert (
        f"<candidate_answer>\n{rows_by_id[order[0]].answer}\n</candidate_answer>"
        in first
    )


def test_invalid_and_refused_judgments_are_stored_failed_and_retried(
    api, env, variant, calls, seen
):
    """AC9: invalid and refused replies are stored failed with their code, leave correctness alone and retry only through POST /judge."""
    cases = [
        case("c1", answer_criteria=CRITERIA, question="Bad [fake-judge-invalid]?"),
        case("c2", answer_criteria=CRITERIA, question="No [fake-judge-refuse]?"),
        case("c3", answer_criteria=CRITERIA, question="Once [fake-judge-fail-once]?"),
        case("c4", answer_criteria=CRITERIA),
    ]
    experiment_id = aligned(api, env, variant, cases=cases)
    judge(api, experiment_id)
    case_of = {r.id: r.case_id for r in rows(experiment_id)}
    by_case: dict[str, list[EvaluationJudgment]] = {}
    for j in judgments(experiment_id):
        by_case.setdefault(case_of[j.result_id], []).append(j)
    assert {j.error_code for j in by_case["c1"]} == {"invalid_output"}
    assert {j.error_code for j in by_case["c2"]} == {"refusal"}
    # rows with the same prompt text share a digest: the first one fails once, the others find it spent
    assert "bad_request" in {j.error_code for j in by_case["c3"]}
    assert {j.status for j in by_case["c4"]} == {"succeeded"}
    assert all(j.output["parsed"] for j in by_case["c1"])
    assert all(j.output["parsed"] is None for j in by_case["c2"])
    aggregated = aggregate(api, experiment_id)
    assert aggregated["judge"]["failed"] >= 8
    for v in aggregated["variants"]:
        assert v["metrics"]["judge"]["correctness"]["denominator"] < 8
    judge(api, experiment_id)
    after = {case_of[j.result_id]: set() for j in judgments(experiment_id)}
    for j in judgments(experiment_id):
        after[case_of[j.result_id]].add(j.status)
    assert after["c3"] == {"succeeded"} and after["c4"] == {"succeeded"}
    assert (
        after["c1"] == after["c2"] == {"failed"} and len(judgments(experiment_id)) == 16
    )
    # nothing was duplicated and a third call retries only the two permanently failing cases
    judge(api, experiment_id)
    assert len(judgments(experiment_id)) == 16


def test_judge_409_when_not_terminal(api, env, variant, calls):
    """A draft experiment cannot be judged."""
    experiment_id = make(api, env, variant, cases=CASES, run=False)
    r = api.post(f"{URL}/{experiment_id}/judge")
    assert (
        r.status_code == 409 and r.json()["error"]["code"] == "experiment_not_terminal"
    )


def test_judge_409_without_succeeded_results(api, env, variant, calls):
    """A terminal experiment with no succeeded row has nothing to judge."""
    experiment_id = aligned(api, env, variant, cases=CASES[:1])
    write_with_retry(
        lambda s: s.execute(
            text(
                "UPDATE evaluation_results SET status = 'failed' WHERE experiment_id = :e"
            ),
            {"e": experiment_id},
        )
    )
    r = api.post(f"{URL}/{experiment_id}/judge")
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_results"


def test_judge_budget_stop_leaves_rows_pending(api, env, variant, calls, seen):
    """What max_llm_calls leaves after the answers is all the judge may spend: it stops with the reason shown and the rest pending."""
    experiment_id = aligned(api, env, variant, cases=CASES, max_llm_calls=17)
    spent = sum(r.usage["llm_calls"] for r in rows(experiment_id))
    judge(api, experiment_id)
    block = aggregate(api, experiment_id)["judge"]
    assert block["succeeded"] == 17 - spent and block["pending"] == 12 - (17 - spent)
    assert block["stopped_reason"] == "max_llm_calls" and len(seen) == 17 - spent


def test_judge_cost_unknown_under_a_ceiling_without_prices(
    api, env, variant, calls, seen
):
    """With a cost ceiling and an unpriced answer row the judge stops as cost_unknown instead of guessing."""
    experiment_id = aligned(
        api, priced(env), variant, cases=CASES, cost_ceiling_usd=100.0
    )
    write_with_retry(
        lambda s: s.execute(
            text(
                "UPDATE evaluation_results SET cost_usd = NULL WHERE experiment_id = :e"
            ),
            {"e": experiment_id},
        )
    )
    judge(api, experiment_id)
    block = aggregate(api, experiment_id)["judge"]
    assert block["stopped_reason"] == "cost_unknown" and block["succeeded"] == 0


def test_evidence_unavailable_fails_the_judgment(api, env, variant, calls, seen):
    """A cited chunk deleted before judging fails that judgment with evidence_unavailable, without a model call."""
    experiment_id = aligned(api, env, variant, cases=CASES[:1])
    cited = {s["chunk_id"] for r in rows(experiment_id) for s in r.selected_sources}
    assert cited
    write_with_retry(lambda s: s.execute(delete(Chunk).where(Chunk.id.in_(cited))))
    judge(api, experiment_id)
    found = judgments(experiment_id)
    assert {j.error_code for j in found} == {"evidence_unavailable"} and not seen


def review(api, judgment_id: str, **body):
    return api.post(f"/api/v1/judgments/{judgment_id}/reviews", json=body)


def test_review_overrides_labelled_human(api, env, variant, calls, seen):
    """AC10: a review replaces only the scored field and labels it human, a later review wins, and reviews are append-only."""
    experiment_id = aligned(api, env, variant, cases=CASES[:1])
    judge(api, experiment_id)
    target = judgments(experiment_id)[0]
    original = target.output
    first = review(api, target.id, correctness=0, note="wrong")
    assert first.status_code == 201, first.text
    scores = first.json()["scores"]
    assert scores["correctness"] == {"score": 0, "source": "human"}
    assert scores["faithfulness"]["source"] == "judge"
    later = review(api, target.id, correctness=2)
    assert later.json()["scores"]["correctness"] == {"score": 2, "source": "human"}
    assert judgments(experiment_id)[0].output == original
    with pytest.raises(DBAPIError, match="append-only|immutable|reviews"):
        write_with_retry(
            lambda s: s.execute(
                text("UPDATE evaluation_reviews SET note = 'x' WHERE id = :i"),
                {"i": first.json()["review"]["id"]},
            )
        )
    assert review(api, target.id).status_code == 422
    assert review(api, target.id, correctness=3).status_code == 422
    drill = api.get(f"{URL}/{experiment_id}/results/cases/c1").json()
    cells = [
        j
        for v in drill["variants"]
        for rep in v["repetitions"]
        for j in rep["judgments"]
        if j["id"] == target.id
    ]
    assert len(cells[0]["reviews"]) == 2
    assert cells[0]["scores"]["correctness"]["source"] == "human"


def test_review_409_on_pending_judgment(api, env, variant, calls):
    """Only a succeeded judgment can be reviewed."""
    experiment_id = aligned(api, env, variant, cases=CASES[:1])
    api.post(f"{URL}/{experiment_id}/judge")
    pending = judgments(experiment_id)[0]
    r = review(api, pending.id, correctness=1)
    assert (
        r.status_code == 409 and r.json()["error"]["code"] == "judgment_not_succeeded"
    )


def test_succeeded_judgment_output_cannot_change(api, env, variant, calls, seen):
    """The database trigger refuses to rewrite or delete a succeeded judgment."""
    experiment_id = aligned(api, env, variant, cases=CASES[:1])
    judge(api, experiment_id)
    target = judgments(experiment_id)[0]
    with pytest.raises(DBAPIError, match="immutable"):
        write_with_retry(
            lambda s: s.execute(
                text("UPDATE evaluation_judgments SET output = '{}' WHERE id = :i"),
                {"i": target.id},
            )
        )
