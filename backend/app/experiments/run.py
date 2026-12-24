"""Experiment run side: status derivation, start (rows before enqueue), cancel and the worker loop."""

import asyncio
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.events import append_event
from app.experiments.read import counts, get_experiment, spend
from app.models import (
    EvaluationCase,
    EvaluationResult,
    EvaluationRun,
    Experiment,
    ExperimentEvent,
    ExperimentVariant,
    RetrievalRun,
    RunSnapshot,
)
from app.retrieval.context import bound_history
from app.retrieval.generate import (
    ABSTAIN_TEXT,
    generate_answer,
    message_cost,
    parse_citations,
)
from app.retrieval.search import HistoryMessage, retrieve
from app.worker import celery_app

TERMINAL = (
    "completed",
    "completed_with_failures",
    "cancelled",
    "budget_stopped",
    "failed",
)
RETRYABLE = ("completed_with_failures", "failed", "cancelled")


def derive_status(counts: dict[str, int], cancelled: bool, budget_hit: bool) -> str:
    """Spec 6.1: cancel wins, then budget, then any failed row; rows left open without either mean the loop broke."""
    if cancelled:
        return "cancelled"
    if budget_hit:
        return "budget_stopped"
    if counts["failed"]:
        return "completed_with_failures"
    if counts["pending"] or counts["running"]:
        return "failed"
    return "completed"


def set_status(session: Session, experiment: Experiment, status: str, **fields) -> None:
    experiment.status = status
    for name, value in fields.items():
        setattr(experiment, name, value)
    append_event(
        session,
        ExperimentEvent,
        "experiment_id",
        experiment.id,
        "experiment_status",
        {"status": status},
    )


def start_experiment(experiment_id: str, retry_failed: bool) -> int:
    """Queue a draft (all V x R x C rows first) or re-queue the unfinished rows of an ended one.

    Returns the HTTP status: 202 when it was queued, 200 when it already was. A queued one is sent again
    (the task is idempotent), which recovers a publish that was lost after the commit."""

    def start(session: Session) -> int:
        experiment = get_experiment(session, experiment_id)
        status = experiment.status
        if status in ("queued", "running"):
            if retry_failed and status == "running":
                raise ApiError("still_running", "The experiment is running.", 409)
            return 200 if status == "running" else 201
        if status == "draft":
            cases = [c["case_id"] for c in experiment.manifest["dataset"]["cases"]]
            variants = session.scalars(
                select(ExperimentVariant.id).where(
                    ExperimentVariant.experiment_id == experiment_id
                )
            ).all()
            session.execute(
                insert(EvaluationRun).on_conflict_do_nothing(),
                [
                    {
                        "experiment_id": experiment_id,
                        "experiment_variant_id": v,
                        "repetition": r,
                    }
                    for v in variants
                    for r in range(1, experiment.repetitions + 1)
                ],
            )
            runs = session.execute(
                select(
                    EvaluationRun.id,
                    EvaluationRun.experiment_variant_id,
                    EvaluationRun.repetition,
                ).where(EvaluationRun.experiment_id == experiment_id)
            ).all()
            session.execute(
                insert(EvaluationResult).on_conflict_do_nothing(),
                [
                    {
                        "evaluation_run_id": run_id,
                        "experiment_id": experiment_id,
                        "experiment_variant_id": variant_id,
                        "repetition": repetition,
                        "case_id": case_id,
                    }
                    for run_id, variant_id, repetition in runs
                    for case_id in cases
                ],
            )
        elif not retry_failed or status not in RETRYABLE:
            raise ApiError("already_finished", "The experiment already finished.", 409)
        else:
            # Attempt and error fields stay readable until the row is claimed again.
            session.execute(
                update(EvaluationResult)
                .where(
                    EvaluationResult.experiment_id == experiment_id,
                    EvaluationResult.status.in_(("failed", "cancelled")),
                )
                .values(status="pending")
            )
            session.execute(
                update(EvaluationRun)
                .where(
                    EvaluationRun.experiment_id == experiment_id,
                    EvaluationRun.status != "completed",
                )
                .values(status="pending", finished_at=None)
            )
        set_status(
            session, experiment, "queued", cancel_requested=False, finished_at=None
        )
        return 202

    code = write_with_retry(start)
    if code != 200:
        celery_app.send_task("app.run_experiment", args=[experiment_id])
    return 200 if code == 201 else code


def cancel_experiment(experiment_id: str) -> None:
    """Flag a queued or running experiment; the task honours it at its next check."""

    def cancel(session: Session) -> None:
        experiment = get_experiment(session, experiment_id)
        if experiment.status == "draft":
            raise ApiError("not_started", "The experiment has not started.", 409)
        if experiment.status in TERMINAL:
            raise ApiError("already_finished", "The experiment already finished.", 409)
        experiment.cancel_requested = True

    write_with_retry(cancel)


INDEX_UNAVAILABLE = ("collection_not_found", "variant_purged", "variant_not_ready")


def claim(session: Session, experiment_id: str) -> dict | None:
    """Spec 6.2 steps 1 to 3: move queued to running, reclaim rows a dead worker left, load the persisted inputs.

    None when the experiment is unknown or ended, which makes a redelivery after cancel or finish harmless."""
    experiment = session.get(Experiment, experiment_id)
    if experiment is None or experiment.status not in ("queued", "running"):
        return None
    now = datetime.now(UTC)
    if experiment.status == "queued":
        set_status(
            session, experiment, "running", started_at=experiment.started_at or now
        )
    limit = now - timedelta(seconds=get_settings().experiment_case_timeout_s)
    for row in session.scalars(
        select(EvaluationResult).where(
            EvaluationResult.experiment_id == experiment_id,
            EvaluationResult.status == "running",
            EvaluationResult.started_at < limit,
        )
    ):
        row.status = "pending"
        row.attempts = [
            *row.attempts,
            {"attempt": row.attempt, "status": "failed", "error_code": "worker_lost"},
        ]
    session.execute(
        update(EvaluationRun)
        .where(
            EvaluationRun.experiment_id == experiment_id,
            EvaluationRun.status == "pending",
        )
        .values(status="running", started_at=now)
    )
    manifest = experiment.manifest
    by_position = {v["position"]: v for v in manifest["variants"]}
    variants = []
    for v in session.scalars(
        select(ExperimentVariant)
        .where(ExperimentVariant.experiment_id == experiment_id)
        .order_by(ExperimentVariant.position)
    ):
        retrieval = session.get(RunSnapshot, v.retrieval_snapshot_id).canonical
        generation = session.get(RunSnapshot, v.generation_snapshot_id).canonical
        index = by_position[v.position]["index_variant"]
        variants.append(
            {
                "id": v.id,
                "kb_id": index["kb_id"],
                "index_variant_id": v.index_variant_id,
                "embedding_model": index["embedding_model"],
                "retrieval_snapshot_id": v.retrieval_snapshot_id,
                "generation_snapshot_id": v.generation_snapshot_id,
                "retrieval": retrieval,
                "generation": generation,
                "pricing": {
                    "currency": generation["pricing"]["currency"],
                    "models": {
                        **retrieval["pricing"]["models"],
                        **generation["pricing"]["models"],
                    },
                },
            }
        )
    questions = dict(
        session.execute(
            select(EvaluationCase.case_id, EvaluationCase.question).where(
                EvaluationCase.version_id == experiment.dataset_version_id
            )
        ).all()
    )
    # A chain is a root case and its descendants in position order; ancestors run before their children.
    ancestors: dict[str, list[str]] = {}
    chains: dict[str, list[dict]] = {}
    for case in manifest["dataset"]["cases"]:
        parent = case["parent_case_id"]
        path = [*ancestors[parent], parent] if parent in ancestors else []
        ancestors[case["case_id"]] = path
        chains.setdefault(path[0] if path else case["case_id"], []).append(
            {
                "case_id": case["case_id"],
                "question": questions[case["case_id"]],
                "ancestors": path,
            }
        )
    return {
        "id": experiment_id,
        "repetitions": experiment.repetitions,
        "case_concurrency": experiment.case_concurrency,
        "max_llm_calls": experiment.max_llm_calls,
        "cost_ceiling": None
        if experiment.cost_ceiling_usd is None
        else Decimal(experiment.cost_ceiling_usd),
        "variants": variants,
        "chains": list(chains.values()),
    }


def stop_reason(session: Session, inputs: dict) -> str | None:
    """Why no new row may start: a cancel request or a spent budget (spec 6.3); None while work may go on."""
    if session.get(Experiment, inputs["id"]).cancel_requested:
        return "cancelled"
    llm_calls, cost = spend(session, inputs["id"])
    if llm_calls >= inputs["max_llm_calls"]:
        return "max_llm_calls"
    if inputs["cost_ceiling"] is not None:
        if cost is None:
            return "cost_unknown"
        if cost >= inputs["cost_ceiling"]:
            return "cost_ceiling"
    return None


def progress(session: Session, experiment_id: str) -> None:
    done = counts(session, experiment_id)
    llm_calls, cost = spend(session, experiment_id)
    append_event(
        session,
        ExperimentEvent,
        "experiment_id",
        experiment_id,
        "progress",
        {
            "planned": sum(done.values()),
            **done,
            "cost_usd": None if cost is None else str(cost),
            "llm_calls": llm_calls,
        },
    )


async def execute_row(inputs: dict, variant: dict, repetition: int, case: dict) -> None:
    """One question of one variant and repetition: claim, history, retrieve, answer, then one short write.

    No database transaction is open during the model, Chroma or file calls."""
    key = (
        EvaluationResult.experiment_variant_id == variant["id"],
        EvaluationResult.repetition == repetition,
        EvaluationResult.case_id == case["case_id"],
    )
    generation = variant["generation"]
    retrieval_config = variant["retrieval"]["config"]["effective"]["retrieval"]
    settings = get_settings()

    def begin(session: Session) -> tuple[int, list[dict] | None] | None:
        """(attempt, history); history is None when an ancestor did not succeed; None when the row is not pending."""
        claimed = session.execute(
            update(EvaluationResult)
            .where(*key, EvaluationResult.status == "pending")
            .values(
                status="running",
                attempt=EvaluationResult.attempt + 1,
                started_at=datetime.now(UTC),
                finished_at=None,
                error_code=None,
                error_message=None,
            )
            .returning(EvaluationResult.attempt)
        ).scalar()
        if claimed is None:
            return None
        prior = {
            r.case_id: r
            for r in session.scalars(
                select(EvaluationResult).where(
                    EvaluationResult.experiment_variant_id == variant["id"],
                    EvaluationResult.repetition == repetition,
                    EvaluationResult.case_id.in_(case["ancestors"]),
                )
            )
        }
        if any(
            a not in prior or prior[a].status != "succeeded" for a in case["ancestors"]
        ):
            return claimed, None
        turns = [
            message
            for a in case["ancestors"]
            for message in (
                {"role": "user", "content": prior[a].question_sent},
                {
                    "role": "assistant",
                    "content": prior[a].answer[: settings.chat_max_message_chars],
                },
            )
        ]
        return claimed, bound_history(
            turns,
            generation["config"]["effective"]["generation"]["history_messages"] // 2,
            retrieval_config["history_max_tokens"],
        )

    began = await asyncio.to_thread(write_with_retry, begin)
    if began is None:
        return
    attempt, history = began
    started = time.perf_counter()
    calls = 0
    retrieval_run_id = None
    try:
        if history is None:
            raise ApiError(
                "parent_failed",
                "An earlier question of the chain did not succeed.",
                409,
            )
        async with asyncio.timeout(settings.experiment_case_timeout_s):
            run = await retrieve(
                variant["kb_id"],
                variant["index_variant_id"],
                case["question"],
                history=[HistoryMessage(**m) for m in history],
                snapshot_id=variant["retrieval_snapshot_id"],
            )
            retrieval_run_id = run.retrieval_run_id
            calls = int(run.rewrite["status"] in ("rewritten", "failed_fallback"))
            generated = None
            if run.sources:
                calls += 1
                generated = await generate_answer(
                    generation_snapshot=generation,
                    question=case["question"],
                    history=history,
                    evidence=run.sources,
                )
        answer = generated.text if generated else ABSTAIN_TEXT
        valid, warnings = parse_citations(answer, {i.source_id for i in run.sources})
        fields = {
            "status": "succeeded",
            "question_sent": case["question"],
            "history_sent": history,
            "rewritten_query": run.rewritten_query,
            "answer": answer,
            "candidates": run.candidates,
            "selected_sources": [
                {
                    "source_id": i.source_id,
                    "chunk_id": i.chunk_id,
                    "filename": i.document["filename"],
                    "section_path": i.section_path,
                    "pages": i.pages,
                    "distance": i.distance,
                }
                for i in run.sources
            ],
            "citations": {
                "valid": valid,
                "invalid": warnings,
                "refused": bool(generated and generated.refused),
            },
            "trace_ref": {
                "retrieval_run_id": run.retrieval_run_id,
                "retrieval_snapshot_id": run.retrieval_snapshot_id,
                "generation_snapshot_id": variant["generation_snapshot_id"],
                "prompt_hashes": {
                    purpose: snapshot["prompts"][purpose]["hash"]
                    for purpose, snapshot in (
                        ("query_rewrite", variant["retrieval"]),
                        ("answer", generation),
                    )
                },
            },
            "usage": {
                "answer": generated and generated.usage,
                "rewrite": run.rewrite["usage"],
                "llm_calls": calls,
            },
            "retrieval_ms": run.metrics["latency_ms"]["total"],
            "generation_ms": generated and generated.generation_ms,
        }
    except Exception as exc:  # noqa: BLE001 - a row failure is stored and never stops the loop
        if isinstance(exc, ApiError):
            code = "index_unavailable" if exc.code in INDEX_UNAVAILABLE else exc.code
            message = exc.message
        elif isinstance(exc, TimeoutError):
            code, message = "case_timeout", "The question exceeded the case timeout."
        else:
            # Only the class name: a provider error text can echo the request.
            code, message = "row_failed", type(exc).__name__
        fields = {
            "status": "failed",
            "question_sent": case["question"],
            "history_sent": history,
            "usage": {"llm_calls": calls},
            "error_code": code,
            "error_message": message,
        }
    fields["total_ms"] = round((time.perf_counter() - started) * 1000)

    def finish(session: Session) -> None:
        """Guarded write: a succeeded row, or a row another attempt reclaimed, is never touched again."""
        row = session.scalar(select(EvaluationResult).where(*key))
        if row.status == "succeeded" or row.attempt != attempt:
            return
        if fields["status"] == "succeeded":
            tokens = session.get(
                RetrievalRun, retrieval_run_id
            ).embedding_tokens_estimated
            fields["usage"]["query_embedding"] = {"tokens": tokens, "estimated": True}
            fields["cost_usd"] = message_cost(
                variant["pricing"],
                fields["usage"],
                variant["embedding_model"],
                variant["retrieval"]["models"]["rewrite"]["id"],
                generation["models"]["generation"]["id"],
            )["amount"]
        for name, value in fields.items():
            setattr(row, name, value)
        row.finished_at = datetime.now(UTC)
        row.attempts = [
            *row.attempts,
            {
                "attempt": attempt,
                "status": fields["status"],
                "error_code": fields.get("error_code"),
            },
        ]
        append_event(
            session,
            ExperimentEvent,
            "experiment_id",
            inputs["id"],
            "case_completed",
            {
                "variant_id": variant["id"],
                "repetition": repetition,
                "case_id": case["case_id"],
                "status": fields["status"],
                "total_ms": fields["total_ms"],
            },
        )
        session.flush()
        progress(session, inputs["id"])

    await asyncio.to_thread(write_with_retry, finish)


def finish_experiment(session: Session, inputs: dict) -> None:
    """Spec 6.2 step 6: derive the end status, cancel the open rows after a cancel, set the run groups, emit the end events."""
    experiment = session.get(Experiment, inputs["id"])
    now_counts = counts(session, inputs["id"])
    if now_counts["running"] or experiment.status in TERMINAL:
        return  # a second loop on the same experiment still works, or already ended it: the last one to finish ends it once
    open_rows = now_counts["pending"]
    reason = stop_reason(session, inputs) if open_rows else None
    if reason == "cancelled":
        session.execute(
            update(EvaluationResult)
            .where(
                EvaluationResult.experiment_id == inputs["id"],
                EvaluationResult.status == "pending",
            )
            .values(status="cancelled")
        )
    final = counts(session, inputs["id"])
    status = derive_status(
        final, reason == "cancelled", reason not in (None, "cancelled")
    )
    by_run: dict[str, dict[str, int]] = {}
    for run_id, row_status, n in session.execute(
        select(
            EvaluationResult.evaluation_run_id, EvaluationResult.status, func.count()
        )
        .where(EvaluationResult.experiment_id == inputs["id"])
        .group_by(EvaluationResult.evaluation_run_id, EvaluationResult.status)
    ):
        by_run.setdefault(run_id, {})[row_status] = n
    now = datetime.now(UTC)
    for run in session.scalars(
        select(EvaluationRun).where(EvaluationRun.experiment_id == inputs["id"])
    ):
        have = by_run.get(run.id, {})
        run.status = (
            "cancelled"
            if have.get("cancelled")
            else "pending"
            if have.get("pending") or have.get("running")
            else "completed_with_failures"
            if have.get("failed")
            else "completed"
        )
        run.finished_at = None if run.status == "pending" else now
    progress(session, inputs["id"])
    set_status(session, experiment, status, finished_at=now)
    llm_calls, cost = spend(session, inputs["id"])
    event, payload = (
        (
            "budget_stopped",
            {
                "reason": reason,
                "llm_calls": llm_calls,
                "cost_usd": None if cost is None else str(cost),
            },
        )
        if status == "budget_stopped"
        else ("error", {"code": "unfinished_rows"})
        if status == "failed"
        else ("completed", {"status": status})
    )
    append_event(
        session, ExperimentEvent, "experiment_id", inputs["id"], event, payload
    )


async def run_loop(experiment_id: str) -> None:
    inputs = await asyncio.to_thread(
        write_with_retry, lambda s: claim(s, experiment_id)
    )
    if inputs is None:
        return

    def stopped() -> str | None:
        with session_scope() as session:
            return stop_reason(session, inputs)

    gate = asyncio.Semaphore(inputs["case_concurrency"])

    async def run_chain(variant: dict, repetition: int, chain: list[dict]) -> None:
        try:
            for case in chain:
                if await asyncio.to_thread(stopped):
                    return
                await execute_row(inputs, variant, repetition, case)
        finally:
            gate.release()

    units = [
        (variant, repetition, chain)
        for variant in inputs["variants"]
        for repetition in range(1, inputs["repetitions"] + 1)
        for chain in inputs["chains"]
    ]
    tasks = []
    for unit in units:
        await gate.acquire()
        if await asyncio.to_thread(stopped):
            gate.release()
            break
        tasks.append(asyncio.create_task(run_chain(*unit)))
    await asyncio.gather(*tasks)
    await asyncio.to_thread(write_with_retry, lambda s: finish_experiment(s, inputs))


def run_experiment_task(experiment_id: str) -> None:
    """The Celery body: one task per experiment, idempotent under redelivery.

    A task-level error (unreadable manifest, a failing write) ends the experiment as `failed` instead of leaving it running."""
    try:
        asyncio.run(run_loop(experiment_id))
    except Exception as exc:
        kind = type(exc).__name__

        def fail(session: Session) -> None:
            experiment = session.get(Experiment, experiment_id)
            if experiment.status in ("queued", "running"):
                set_status(
                    session,
                    experiment,
                    "failed",
                    finished_at=datetime.now(UTC),
                    error={"code": "task_failed", "type": kind},
                )
                append_event(
                    session,
                    ExperimentEvent,
                    "experiment_id",
                    experiment_id,
                    "error",
                    {"code": "task_failed"},
                )

        write_with_retry(fail)
        raise


def reconcile_experiments() -> list[str]:
    """One recovery pass: re-send the task of a running experiment with no row start and no event for twice the case timeout.

    A killed worker leaves its message unacknowledged until the broker's visibility timeout (hours); this recovers sooner.
    The `requeued` event restarts the clock, so a dead queue is retried once per window, not once per pass."""
    cutoff = datetime.now(UTC) - timedelta(
        seconds=2 * get_settings().experiment_case_timeout_s
    )

    def requeue(session: Session) -> list[str]:
        stale = []
        for experiment_id in session.scalars(
            select(Experiment.id).where(Experiment.status == "running")
        ):
            newest = max(
                session.scalar(
                    select(func.max(ExperimentEvent.created_at)).where(
                        ExperimentEvent.experiment_id == experiment_id
                    )
                ),
                session.scalar(
                    select(func.max(EvaluationResult.started_at)).where(
                        EvaluationResult.experiment_id == experiment_id
                    )
                )
                or cutoff,
            )
            if newest < cutoff:
                append_event(
                    session,
                    ExperimentEvent,
                    "experiment_id",
                    experiment_id,
                    "requeued",
                    {},
                )
                stale.append(experiment_id)
        return stale

    stale = write_with_retry(requeue)
    for experiment_id in stale:
        celery_app.send_task("app.run_experiment", args=[experiment_id])
    return stale
