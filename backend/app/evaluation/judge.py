"""The LLM judge: one blinded judgment per (result, judge snapshot), idempotent, budget-bound (spec 6)."""

import asyncio
import time
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from typing import Literal

from langchain_core.exceptions import ModelRefusalError
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.ai import chat_model
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.events import append_event
from app.experiments.read import get_experiment, spend
from app.experiments.run import TERMINAL
from app.ingestion.pipeline import backoff_delay
from app.ingestion.summarize import ChunkError, failure_values, is_transient
from app.models import (
    EvaluationCase,
    EvaluationJudgment,
    EvaluationResult,
    Experiment,
    ExperimentEvent,
    ExperimentVariant,
    IndexVariant,
    RunSnapshot,
)
from app.pipeline_config import estimate_cost
from app.prompts import render
from app.retrieval.context import EvidenceItem, neutralize_wrapper_tags, wrap_evidence
from app.retrieval.search import resolve_chunks
from app.worker import celery_app

J = EvaluationJudgment


class JudgeResult(BaseModel):
    """Strict-compatible: every field required, no defaults. `criteria_met` must match the case's criteria."""

    criteria_met: list[bool]
    correctness: Literal[0, 1, 2]
    faithfulness: Literal[0, 1, 2]
    unsupported_claims: list[str]
    abstained: bool
    rationale: str


def of_experiment(experiment_id: str):
    return J.result_id.in_(
        select(EvaluationResult.id).where(
            EvaluationResult.experiment_id == experiment_id
        )
    )


def start_judge(experiment_id: str) -> int:
    """Create the missing judgments, reset failed ones and queue the task; returns 202, or 200 when nothing is pending or a run is going."""

    def start(session: Session) -> int:
        experiment = get_experiment(session, experiment_id)
        if experiment.status not in TERMINAL:
            raise ApiError(
                "experiment_not_terminal", "The experiment has not finished.", 409
            )
        succeeded = session.scalars(
            select(EvaluationResult.id).where(
                EvaluationResult.experiment_id == experiment_id,
                EvaluationResult.status == "succeeded",
            )
        ).all()
        if not succeeded:
            raise ApiError(
                "no_results", "The experiment has no succeeded results.", 409
            )
        if session.scalar(
            select(func.count()).where(
                of_experiment(experiment_id), J.status == "running"
            )
        ):
            return 200  # a second task would release the first one's running rows in prepare and judge them twice
        judge = experiment.manifest["judge"]
        now = datetime.now(UTC)
        session.execute(
            insert(J).on_conflict_do_nothing(
                index_elements=[J.result_id, J.judge_snapshot_id]
            ),
            [
                {
                    "result_id": result_id,
                    "judge_snapshot_id": judge["snapshot_id"],
                    "prompt_version_id": judge["prompt"]["version_id"],
                    "requested_model": judge["model"],
                    "created_at": now,
                }
                for result_id in succeeded
            ],
        )
        session.execute(
            update(J)
            .where(
                of_experiment(experiment_id),
                J.judge_snapshot_id == judge["snapshot_id"],
                J.status == "failed",
            )
            .values(
                status="pending", error_code=None, error_message=None, finished_at=None
            )
        )
        if not session.scalar(
            select(func.count()).where(
                of_experiment(experiment_id), J.status == "pending"
            )
        ):
            return 200
        append_event(
            session,
            ExperimentEvent,
            "experiment_id",
            experiment_id,
            "judge_started",
            {},
        )
        return 202

    code = write_with_retry(start)
    if code == 202:
        celery_app.send_task("app.run_judge", args=[experiment_id])
    return code


def release(session: Session, experiment_id: str) -> None:
    """Rows a dead delivery left running go back to pending; only the redelivered or failed task calls this."""
    session.execute(
        update(J)
        .where(of_experiment(experiment_id), J.status == "running")
        .values(status="pending")
    )


def prepare(session: Session, experiment_id: str) -> dict:
    """The pending judgments in the seeded shuffle order and the inputs every one shares."""
    experiment = session.get(Experiment, experiment_id)
    judge = experiment.manifest["judge"]
    snapshot = session.get(RunSnapshot, judge["snapshot_id"]).canonical
    release(session, experiment_id)
    pending = session.execute(
        select(J.id, J.result_id).where(
            of_experiment(experiment_id),
            J.judge_snapshot_id == judge["snapshot_id"],
            J.status == "pending",
        )
    ).all()
    return {
        "experiment_id": experiment_id,
        "dataset_version_id": experiment.dataset_version_id,
        "snapshot": snapshot,
        "model": judge["model"],
        "ids": [
            i
            for i, r in sorted(
                pending,
                key=lambda p: sha256(f"{experiment_id}|{p[1]}".encode()).digest(),
            )
        ],
    }


def budget_stop(session: Session, experiment_id: str) -> str | None:
    """Why no further judge call may start: what T17 left of max_llm_calls and the cost ceiling is spent."""
    experiment = session.get(Experiment, experiment_id)
    llm_calls, cost = spend(session, experiment_id)
    judged = session.scalar(
        select(func.coalesce(func.sum(J.attempt), 0)).where(
            of_experiment(experiment_id)
        )
    )
    if llm_calls + judged >= experiment.max_llm_calls:
        return "max_llm_calls"
    if experiment.cost_ceiling_usd is None:
        return None
    rows = session.execute(
        select(J.status, J.cost_usd).where(
            of_experiment(experiment_id), J.status.in_(("succeeded", "failed"))
        )
    ).all()
    if cost is None or any(s == "succeeded" and c is None for s, c in rows):
        return "cost_unknown"
    if cost + sum(Decimal(c) for _, c in rows if c) >= Decimal(
        experiment.cost_ceiling_usd
    ):
        return "cost_ceiling"
    return None


def claim(
    session: Session, ctx: dict, judgment_id: str
) -> tuple[int | None, str | None]:
    """(attempt, None) for a claimed row, (None, reason) when the budget is spent, (None, None) when taken."""
    reason = budget_stop(session, ctx["experiment_id"])
    if reason:
        return None, reason
    attempt = session.execute(
        update(J)
        .where(J.id == judgment_id, J.status == "pending")
        .values(status="running", attempt=J.attempt + 1)
        .returning(J.attempt)
    ).scalar()
    return attempt, None


async def judge_call(ctx: dict, judgment_id: str) -> dict:
    """Read, ask the model, validate: the values of the final write. No transaction is open during the call."""
    snapshot = ctx["snapshot"]

    def read() -> tuple:
        with session_scope() as session:
            result = session.get(
                EvaluationResult, session.get(J, judgment_id).result_id
            )
            case = session.scalar(
                select(EvaluationCase).where(
                    EvaluationCase.version_id == ctx["dataset_version_id"],
                    EvaluationCase.case_id == result.case_id,
                )
            )
            variant = session.get(ExperimentVariant, result.experiment_variant_id)
            kb_id = session.get(
                IndexVariant, variant.index_variant_id
            ).knowledge_base_id
            return (
                result.answer,
                result.selected_sources,
                case.question,
                case.answer_criteria,
                kb_id,
                variant.index_variant_id,
            )

    (
        answer,
        sources,
        question,
        raw_criteria,
        kb_id,
        index_variant_id,
    ) = await asyncio.to_thread(read)
    chunks, dropped = await asyncio.to_thread(
        resolve_chunks, kb_id, index_variant_id, [s["chunk_id"] for s in sources]
    )
    if dropped:
        error = ChunkError("evidence_unavailable", "A cited chunk is no longer stored.")
        return {"status": "failed", "error": failure_values(error)}
    criteria = [" ".join(c.split()) for c in raw_criteria]
    evidence = [
        wrap_evidence(
            EvidenceItem(
                source_id=s["source_id"],
                chunk_id=s["chunk_id"],
                rank=n,
                distance=s["distance"],
                document=chunks[s["chunk_id"]]["document"],
                section_path=chunks[s["chunk_id"]]["section_path"],
                pages=chunks[s["chunk_id"]]["pages"],
                text=chunks[s["chunk_id"]]["original_text"],
                table_html=chunks[s["chunk_id"]]["table_html"],
                content_hash=chunks[s["chunk_id"]]["content_hash"],
                text_tokens_estimated=0,
                assets=[],
            )
        )
        for n, s in enumerate(sources, 1)
    ]
    rendered = render(
        {**snapshot["prompts"]["eval_judge"], "purpose": "eval_judge"},
        {
            "question": question,
            "answer_criteria": "\n".join(
                f"{n}. {c}" for n, c in enumerate(criteria, 1)
            ),
            "candidate_answer": f"<candidate_answer>\n{neutralize_wrapper_tags(answer)}\n</candidate_answer>",
            "evidence_text": "\n\n".join(evidence),
            "rubric": snapshot["config"]["effective"]["evaluation"]["rubric"],
        },
    )
    generation = snapshot["config"]["effective"]["generation"]
    llm = chat_model(
        ctx["model"], timeout=generation["timeout_s"], max_retries=0
    ).with_structured_output(
        JudgeResult, method="json_schema", include_raw=True, strict=True
    )
    messages = [SystemMessage(rendered["system"]), HumanMessage(rendered["user"])]
    settings = get_settings()
    tries = 0
    started = time.perf_counter()
    while True:
        tries += 1
        try:
            out = await llm.ainvoke(messages)
            break
        except Exception as exc:  # noqa: BLE001 - failure_values re-raises anything unclassified
            if is_transient(exc) and tries <= generation["max_retries"]:
                await asyncio.sleep(
                    backoff_delay(
                        tries,
                        settings.pipeline_backoff_base_s,
                        settings.pipeline_backoff_cap_s,
                    )
                )
                continue
            return {"status": "failed", "error": failure_values(exc)}
    raw, parsed = out["raw"], out["parsed"]
    usage = raw.usage_metadata
    cost = estimate_cost(
        snapshot["pricing"], ctx["model"], usage["input_tokens"], usage["output_tokens"]
    )
    values = {
        "output": {
            "parsed": parsed and parsed.model_dump(),
            "raw_text": raw.text or None,
        },
        "usage": {
            k: usage[k] for k in ("input_tokens", "output_tokens", "total_tokens")
        },
        "returned_model": raw.response_metadata.get("model_name"),
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "cost_usd": None if cost is None else str(cost),
    }
    if out["parsing_error"]:
        error = out["parsing_error"]
    elif parsed is None:
        error = ModelRefusalError("The model returned no structured reply.")
    elif len(parsed.criteria_met) != len(criteria):
        error = ChunkError(
            "invalid_output",
            f"criteria_met has {len(parsed.criteria_met)} entries for {len(criteria)} criteria.",
        )
    else:
        return {**values, "status": "succeeded"}
    return {**values, "status": "failed", "error": failure_values(error)}


def finish(
    session: Session, experiment_id: str, judgment_id: str, attempt: int, values: dict
) -> None:
    """The guarded write: a stale delivery (the row is no longer this attempt) changes nothing."""
    judgment = session.get(J, judgment_id)
    if judgment.status != "running" or judgment.attempt != attempt:
        return
    error = values.pop("error", None)
    for name, value in values.items():
        setattr(judgment, name, value)
    judgment.error_code = error and error["code"]
    judgment.error_message = error and error["message"]
    judgment.attempts = [
        *judgment.attempts,
        {
            "attempt": attempt,
            "status": values["status"],
            "error_code": judgment.error_code,
        },
    ]
    judgment.finished_at = datetime.now(UTC)
    session.flush()
    append_event(
        session,
        ExperimentEvent,
        "experiment_id",
        experiment_id,
        "judge_progress",
        dict(
            session.execute(
                select(J.status, func.count())
                .where(of_experiment(experiment_id))
                .group_by(J.status)
            ).all()
        ),
    )


async def run_judge(experiment_id: str) -> None:
    ctx = await asyncio.to_thread(write_with_retry, lambda s: prepare(s, experiment_id))
    gate = asyncio.Semaphore(
        ctx["snapshot"]["config"]["effective"]["evaluation"]["concurrency"]
    )
    stopped: list[str] = []

    async def judge(judgment_id: str) -> None:
        async with gate:
            if stopped:
                return
            attempt, reason = await asyncio.to_thread(
                write_with_retry, lambda s: claim(s, ctx, judgment_id)
            )
            if reason:
                stopped.append(reason)
            if attempt is None:
                return
            values = await judge_call(ctx, judgment_id)
            await asyncio.to_thread(
                write_with_retry,
                lambda s: finish(s, experiment_id, judgment_id, attempt, values),
            )

    await asyncio.gather(*(judge(i) for i in ctx["ids"]))
    await asyncio.to_thread(
        write_with_retry,
        lambda s: append_event(
            s,
            ExperimentEvent,
            "experiment_id",
            experiment_id,
            "judge_finished",
            {"stopped_reason": stopped[0] if stopped else None},
        ),
    )


def run_judge_task(experiment_id: str) -> None:
    """The Celery body. A task-level error releases the claimed rows and is recorded, like `run_experiment_task`."""
    try:
        asyncio.run(run_judge(experiment_id))
    except Exception as exc:
        kind = type(exc).__name__

        def fail(session: Session) -> None:
            release(session, experiment_id)
            append_event(
                session,
                ExperimentEvent,
                "experiment_id",
                experiment_id,
                "judge_finished",
                {"stopped_reason": "task_failed", "type": kind},
            )

        write_with_retry(fail)
        raise
