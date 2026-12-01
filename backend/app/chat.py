"""Chat: start a message, run its generation as an API-process task, reconcile after a restart."""

import asyncio
import logging
import time
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.api.elements import locate_elements, read_json
from app.canonical import canonical_hash
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.ingestion.summarize import failure_values
from app.logging import correlation_id_var
from app.models import (
    Chunk,
    Citation,
    Conversation,
    IndexVariant,
    Message,
    MessageEvent,
    RetrievalRun,
    RunSnapshot,
)
from app.pipeline_config import latest_default_version
from app.retrieval.generate import generate_answer, message_cost, parse_citations
from app.retrieval.search import HistoryMessage, retrieve
from app.snapshots import create_snapshot

log = logging.getLogger(__name__)

ABSTAIN_TEXT = "I could not find evidence in this knowledge base to answer that."
DEFAULT_TITLE = "New conversation"
OPTION_FIELDS = (
    "config_version_id",
    "answer_prompt_version_id",
    "query_rewrite_prompt_version_id",
)
# Kept in a module dict so a task is not garbage collected; the route's request ending never cancels it.
tasks: dict[str, asyncio.Task] = {}


def append_event(
    session: Session, message_id: str, event_type: str, payload: dict
) -> None:
    """Next sequence for the message, in the caller's transaction."""
    last = session.scalar(
        select(func.max(MessageEvent.sequence)).where(
            MessageEvent.message_id == message_id
        )
    )
    session.add(
        MessageEvent(
            message_id=message_id,
            sequence=(last or 0) + 1,
            event_type=event_type,
            payload=payload,
            created_at=datetime.now(UTC),
        )
    )


def message_out(session: Session, m: Message) -> dict:
    """The API shape of a message (JSON-safe); `generation` is read from its snapshot, never copied."""
    generation = None
    if m.generation_snapshot_id:
        canonical = session.get(RunSnapshot, m.generation_snapshot_id).canonical
        prompt = canonical["prompts"]["answer"]
        generation = {
            "mode": "skipped_no_evidence" if m.abstained else "model",
            "snapshot_id": m.generation_snapshot_id,
            "model": canonical["models"]["generation"]["id"],
            "prompt_version_id": prompt["version_id"],
            "prompt_revision": prompt["revision"],
            "prompt_hash": prompt["hash"],
            "config_version_id": canonical["config"]["version_id"],
        }
    rows = sorted(
        session.scalars(select(Citation).where(Citation.message_id == m.id)),
        key=lambda c: c.marker_spans[0][0],
    )
    present = set(
        session.scalars(
            select(Chunk.id).where(Chunk.id.in_([c.chunk_id for c in rows]))
        )
    )
    return {
        "id": m.id,
        "conversation_id": m.conversation_id,
        "role": m.role,
        "content": m.content,
        "status": m.status,
        "reply_to_message_id": m.reply_to_message_id,
        "model": m.model,
        "usage": m.usage,
        "latency_ms": m.latency_ms,
        "cost": m.cost,
        "error": m.error,
        "abstained": m.abstained,
        "citation_warnings": m.citation_warnings,
        "retrieval_run_id": session.scalar(
            select(RetrievalRun.id).where(RetrievalRun.message_id == m.id)
        ),
        "created_at": m.created_at.isoformat(),
        "completed_at": m.completed_at and m.completed_at.isoformat(),
        "generation": generation,
        "citations": [
            {
                **{
                    k: getattr(c, k)
                    for k in [
                        "id",
                        "source_id",
                        "chunk_id",
                        "document_id",
                        "document_version_id",
                        "filename",
                        "section_path",
                        "pages",
                        "primary_page",
                        "element_refs",
                        "bbox_frac",
                        "marker_spans",
                        "reference_status",
                        "support_status",
                    ]
                },
                "evidence_available": c.chunk_id in present,
            }
            for c in rows
        ],
    }


def add_assistant(session: Session, user: Message) -> Message:
    """The assistant placeholder for a user message: capacity checks, its own generation snapshot (from the user
    message's stored options, so a retry never picks up a newer default), the `message.created` event."""
    conversation = session.get(Conversation, user.conversation_id)
    if session.get(IndexVariant, conversation.index_variant_id).status != "ready":
        raise ApiError("index_unavailable", "The pinned index is not ready.", 409)
    if session.scalar(
        select(Message.id).where(
            Message.conversation_id == conversation.id,
            Message.status.in_(("pending", "streaming")),
        )
    ):
        raise ApiError(
            "conversation_busy", "This conversation is still generating.", 409
        )
    # shortcut: checked here in a worker thread before launch registers the task, so concurrent requests can
    # overshoot the cap by a few; upgrade by reserving the slot under a lock when exactness matters.
    if len(tasks) >= get_settings().chat_max_concurrent_generations:
        raise ApiError(
            "too_many_generations",
            "Too many answers are generating, retry shortly.",
            429,
        )
    options = user.request_options
    answer_prompt = options["answer_prompt_version_id"]
    snapshot = create_snapshot(
        session,
        kind="generation",
        config_version_id=options["config_version_id"],
        prompt_version_ids={"answer": answer_prompt} if answer_prompt else None,
    )
    now = datetime.now(UTC)
    assistant = Message(
        conversation_id=conversation.id,
        role="assistant",
        content="",
        status="pending",
        reply_to_message_id=user.id,
        model=snapshot.canonical["models"]["generation"]["id"],
        generation_snapshot_id=snapshot.id,
        abstained=False,
        created_at=now,
    )
    session.add(assistant)
    session.flush()
    append_event(
        session,
        assistant.id,
        "message.created",
        {
            "user_message": message_out(session, user),
            "assistant_message_id": assistant.id,
        },
    )
    conversation.updated_at = now
    return assistant


def start_message(conversation_id: str, body: dict) -> tuple[Message, Message, bool]:
    """The one write transaction that starts a turn (no external call): user message, assistant placeholder and
    first event; the same key and body replays the stored pair. Returns (user, assistant, replayed)."""
    fields = {k: body.get(k) for k in ("content", *OPTION_FIELDS)}
    digest = canonical_hash(fields)
    key = str(body["idempotency_key"])

    def start(s: Session) -> tuple[Message, Message, bool]:
        conversation = s.get(Conversation, conversation_id)
        if conversation is None:
            raise ApiError("conversation_not_found", "No such conversation.", 404)
        existing = s.scalar(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.idempotency_key == key,
            )
        )
        if existing:
            if existing.request_hash != digest:
                raise ApiError(
                    "idempotency_conflict",
                    "This idempotency key was used with a different request.",
                    409,
                )
            newest = s.scalars(
                select(Message)
                .where(Message.reply_to_message_id == existing.id)
                .order_by(Message.created_at.desc())
            ).first()
            return existing, newest, True
        now = datetime.now(UTC)
        user = Message(
            conversation_id=conversation_id,
            role="user",
            content=body["content"],
            status="completed",
            idempotency_key=key,
            request_hash=digest,
            request_options={
                **{k: body.get(k) for k in OPTION_FIELDS},
                "config_version_id": body.get("config_version_id")
                or latest_default_version(s).id,
            },
            abstained=False,
            created_at=now,
            completed_at=now,
        )
        s.add(user)
        s.flush()
        assistant = add_assistant(s, user)
        if conversation.title == DEFAULT_TITLE:
            conversation.title = body["content"][:60]
        return user, assistant, False

    return write_with_retry(start)


def retry_message(conversation_id: str, assistant_id: str) -> Message:
    """A new assistant message for the same user message, only from the newest failed or interrupted attempt."""

    def retry(s: Session) -> Message:
        failed = s.get(Message, assistant_id)
        if (
            failed is None
            or failed.conversation_id != conversation_id
            or failed.role != "assistant"
        ):
            raise ApiError("message_not_found", "No such message.", 404)
        newest = s.scalar(
            select(Message.id)
            .where(Message.reply_to_message_id == failed.reply_to_message_id)
            .order_by(Message.created_at.desc())
        )
        if failed.status not in ("failed", "interrupted") or newest != failed.id:
            raise ApiError(
                "not_retryable", "Only the newest failed answer can be retried.", 409
            )
        return add_assistant(s, s.get(Message, failed.reply_to_message_id))

    return write_with_retry(retry)


def launch(assistant_id: str) -> None:
    """Start the generation task for an assistant message."""
    task = asyncio.create_task(run_generation(assistant_id))
    tasks[assistant_id] = task
    task.add_done_callback(lambda _: tasks.pop(assistant_id, None))


async def run_generation(assistant_id: str) -> None:
    """Retrieve, generate, verify citations and persist; every outcome ends in a terminal state and event.
    No transaction is open across retrieval, generation or file reads."""
    started = time.perf_counter()
    flush_s = get_settings().chat_delta_flush_ms / 1000

    def load() -> tuple:
        with session_scope() as s:
            assistant = s.get(Message, assistant_id)
            user = s.get(Message, assistant.reply_to_message_id)
            conversation = s.get(Conversation, assistant.conversation_id)
            snapshot = s.get(RunSnapshot, assistant.generation_snapshot_id).canonical
            prior = s.scalars(
                select(Message)
                .where(
                    Message.conversation_id == conversation.id,
                    Message.status == "completed",
                    Message.content != "",
                    Message.created_at < user.created_at,
                )
                .order_by(Message.created_at.desc())
                .limit(
                    snapshot["config"]["effective"]["generation"]["history_messages"]
                )
            )
            history = [
                {
                    "role": m.role,
                    "content": m.content[: get_settings().chat_max_message_chars],
                }
                for m in reversed(list(prior))
            ]
            return (
                conversation.knowledge_base_id,
                conversation.index_variant_id,
                user.content,
                user.request_options,
                snapshot,
                history,
            )

    buffer = content = ""
    first = None
    last_flush = started

    async def flush() -> None:
        nonlocal buffer, content
        if not buffer:
            return
        text, buffer = buffer, ""
        content += text

        def write(s: Session) -> None:
            s.get(Message, assistant_id).content = content
            append_event(s, assistant_id, "delta", {"text": text})

        await asyncio.to_thread(write_with_retry, write)

    async def on_delta(text: str) -> None:
        nonlocal buffer, first, last_flush
        first = first or time.perf_counter()
        buffer += text
        if time.perf_counter() - last_flush >= flush_s:
            await flush()
            last_flush = time.perf_counter()

    try:
        (
            kb_id,
            variant_id,
            question,
            options,
            snapshot,
            history,
        ) = await asyncio.to_thread(load)

        def start(s: Session) -> None:
            # a cancelled task's thread can still land here after the row was interrupted; never resurrect it
            s.execute(
                update(Message)
                .where(Message.id == assistant_id, Message.status == "pending")
                .values(status="streaming")
            )

        await asyncio.to_thread(write_with_retry, start)
        run = await retrieve(
            kb_id,
            variant_id,
            question,
            history=[HistoryMessage(**m) for m in history],
            config_version_id=options["config_version_id"],
            rewrite_prompt_version_id=options["query_rewrite_prompt_version_id"],
            message_id=assistant_id,
        )
        await asyncio.to_thread(
            write_with_retry,
            lambda s: append_event(
                s,
                assistant_id,
                "retrieval",
                {
                    "retrieval_run_id": run.retrieval_run_id,
                    "sources": [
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
                },
            ),
        )
        generated = None
        if run.sources:
            generated = await generate_answer(
                generation_snapshot=snapshot,
                question=question,
                history=history,
                evidence=run.sources,
                on_delta=on_delta,
            )
        else:
            buffer = ABSTAIN_TEXT
        await flush()
        valid, warnings = parse_citations(content, {i.source_id for i in run.sources})
        cited = [i for i in run.sources if i.source_id in valid]

        def read_final() -> tuple:
            """Element boxes per cited chunk (the elements file is read once per run) and the pricing basis."""
            with session_scope() as s:
                rows = s.execute(
                    select(Chunk.id, Chunk.run_id, Chunk.source_elements).where(
                        Chunk.id.in_([i.chunk_id for i in cited])
                    )
                ).all()
                located = {
                    run_id: locate_elements(read_json(s, run_id, "elements_enriched"))
                    for run_id in {r.run_id for r in rows if r.source_elements}
                }
                places = {}
                for chunk_id, run_id, refs in rows:
                    ids = list(dict.fromkeys(r["element_id"] for r in refs))
                    boxes = []
                    for i in ids:
                        place = located[run_id][i]
                        if place["bbox_frac"]:
                            x0, y0, x1, y1 = place["bbox_frac"]
                            boxes.append(
                                {
                                    "element_id": i,
                                    "page": place["page"],
                                    "x0": x0,
                                    "y0": y0,
                                    "x1": x1,
                                    "y1": y1,
                                }
                            )
                    places[chunk_id] = (ids, boxes)
                stored = s.get(RetrievalRun, run.retrieval_run_id)
                retrieval = s.get(RunSnapshot, stored.retrieval_snapshot_id).canonical
                return (
                    places,
                    stored.embedding_model,
                    stored.embedding_tokens_estimated,
                    retrieval["models"]["rewrite"]["id"],
                    {
                        "currency": snapshot["pricing"]["currency"],
                        "models": {
                            **retrieval["pricing"]["models"],
                            **snapshot["pricing"]["models"],
                        },
                    },
                )

        (
            places,
            embedding_model,
            embedding_tokens,
            rewrite_model,
            pricing,
        ) = await asyncio.to_thread(read_final)
        usage = {
            "answer": generated and generated.usage,
            "rewrite": run.rewrite["usage"],
            "query_embedding": {"tokens": embedding_tokens, "estimated": True},
        }
        answer_model = snapshot["models"]["generation"]["id"]
        done = time.perf_counter()
        latency = {
            "ttft": first and round((first - started) * 1000),
            "retrieval": run.metrics["latency_ms"]["total"],
            "generation": generated and generated.generation_ms,
            "total": round((done - started) * 1000),
        }

        def finish(s: Session) -> None:
            now = datetime.now(UTC)
            m = s.get(Message, assistant_id)
            m.content = content
            m.status = "completed"
            m.usage = usage
            m.latency_ms = latency
            m.cost = message_cost(
                pricing, usage, embedding_model, rewrite_model, answer_model
            )
            m.abstained = generated is None
            m.citation_warnings = warnings
            m.completed_at = now
            for item in cited:
                ids, boxes = places.get(item.chunk_id, ([], []))
                s.add(
                    Citation(
                        message_id=assistant_id,
                        source_id=item.source_id,
                        chunk_id=item.chunk_id,
                        document_id=item.document["id"],
                        document_version_id=item.document["version_id"],
                        filename=item.document["filename"],
                        section_path=item.section_path,
                        pages=item.pages,
                        primary_page=item.pages[0] if item.pages else None,
                        element_refs=ids,
                        bbox_frac=boxes,
                        marker_spans=valid[item.source_id],
                        reference_status="valid",
                        support_status="unverified",
                        created_at=now,
                    )
                )
            s.flush()
            out = message_out(s, m)
            append_event(
                s,
                assistant_id,
                "citations",
                {"citations": out["citations"], "warnings": warnings},
            )
            append_event(s, assistant_id, "final", {"message": out})
            s.get(Conversation, m.conversation_id).updated_at = now

        await asyncio.to_thread(write_with_retry, finish)
    except Exception as exc:  # noqa: BLE001 - a background task must always end in a terminal state
        if isinstance(exc, ApiError):
            error = {"code": exc.code, "message": exc.message}
        else:
            try:
                error = failure_values(exc)  # re-raises what it cannot classify
            except Exception:
                log.exception(
                    "chat generation failed unexpectedly message=%s", assistant_id
                )
                error = {"code": "internal_error", "message": "Generation failed."}
        await flush()  # the partial text stays

        def fail(s: Session) -> None:
            m = s.get(Message, assistant_id)
            m.status, m.error, m.completed_at = "failed", error, datetime.now(UTC)
            append_event(
                s,
                assistant_id,
                "error",
                {**error, "correlation_id": correlation_id_var.get()},
            )

        try:
            await asyncio.to_thread(write_with_retry, fail)
        except Exception:
            # startup reconciliation interrupts the row; log the id only, never content
            log.exception("chat failure could not be recorded message=%s", assistant_id)


def interrupt_streaming() -> None:
    """Startup: tasks do not survive a restart, so every pending or streaming answer becomes `interrupted`
    (partial text kept) with a terminal `error` event.
    shortcut: with several API processes one would interrupt another's running task; a lease is the upgrade."""

    def interrupt(s: Session) -> None:
        for m in s.scalars(
            select(Message).where(Message.status.in_(("pending", "streaming")))
        ):
            error = {
                "code": "interrupted",
                "message": "The server restarted mid-answer.",
            }
            m.status, m.error, m.completed_at = "interrupted", error, datetime.now(UTC)
            append_event(
                s, m.id, "error", {**error, "correlation_id": correlation_id_var.get()}
            )

    write_with_retry(interrupt)


async def cancel_generation(conversation_id: str) -> None:
    """Cancel and await this conversation's running tasks (before its rows are deleted)."""

    def active() -> list[str]:
        with session_scope() as s:
            return list(
                s.scalars(
                    select(Message.id).where(
                        Message.conversation_id == conversation_id,
                        Message.status.in_(("pending", "streaming")),
                    )
                )
            )

    running = [tasks[i] for i in await asyncio.to_thread(active) if i in tasks]
    for task in running:
        task.cancel()
    await asyncio.gather(*running, return_exceptions=True)


async def delete_conversation(conversation_id: str) -> None:
    """Stop its running task, then delete its runs (no FK links them) and the conversation; messages, events
    and citations cascade."""
    await cancel_generation(conversation_id)

    def remove(s: Session) -> None:
        s.execute(
            delete(RetrievalRun).where(
                RetrievalRun.message_id.in_(
                    select(Message.id).where(Message.conversation_id == conversation_id)
                )
            )
        )
        if (
            s.execute(
                delete(Conversation).where(Conversation.id == conversation_id)
            ).rowcount
            == 0
        ):
            raise ApiError("conversation_not_found", "No such conversation.", 404)

    await asyncio.to_thread(write_with_retry, remove)
