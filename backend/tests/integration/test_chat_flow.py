# ruff: noqa: F811
"""Chat generation over real Chroma and a file DB: start, run, idempotency, failure, reconciliation, snapshots."""

import asyncio
import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, select, update

from app import ai, chat, vector_store
from app.ai import FAKE_USAGE, FakeEmbeddings
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.models import (
    Artifact,
    Chunk,
    Citation,
    ConfigVersion,
    Conversation,
    Message,
    MessageEvent,
    Prompt,
    PromptVersion,
    RetrievalRun,
    RunSnapshot,
)
from app.pipeline_config import save_version
from app.prompts import create_prompt
from app.prompts import save_version as save_prompt
from tests.integration.test_chunks_api import ELEMENTS
from tests.integration.test_retrieval_evidence import (  # noqa: F401
    embedder,
    variant,
    with_retrieval,
)

QUESTION = "what is chunk 7? [fake-markdown]"


@pytest.fixture
def conv(env, variant, monkeypatch):
    """A conversation pinned to the ready variant, with the fake chat model on."""
    monkeypatch.setenv("RAG_FAKE_AI", "1")
    get_settings.cache_clear()
    now = datetime.now(UTC)

    def add(s):
        c = Conversation(
            knowledge_base_id="kb", index_variant_id=variant.id, title=chat.DEFAULT_TITLE,
            created_at=now, updated_at=now,
        )  # fmt: skip
        s.add(c)
        s.flush()
        return c.id

    return write_with_retry(add)


def body(content=QUESTION, **fields) -> dict:
    return {"content": content, "idempotency_key": str(uuid.uuid4()), **fields}


def ask(conv, content=QUESTION, **fields) -> Message:
    """Start a turn and run its generation to the end; returns the assistant row, re-read."""
    _, assistant, _ = chat.start_message(conv, body(content, **fields))
    asyncio.run(chat.run_generation(assistant.id))
    return get(assistant.id)


def get(message_id: str) -> Message:
    with session_scope() as s:
        return s.get(Message, message_id)


def events(message_id: str) -> list[MessageEvent]:
    with session_scope() as s:
        return list(
            s.scalars(
                select(MessageEvent)
                .where(MessageEvent.message_id == message_id)
                .order_by(MessageEvent.sequence)
            )
        )


def citations(message_id: str) -> list[Citation]:
    with session_scope() as s:
        return list(
            s.scalars(select(Citation).where(Citation.message_id == message_id))
        )


def count(model) -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(model))


def locate_elements_for_all_chunks(storage_root: Path) -> None:
    """The variant's chunks all cite source element e1; this stores a one-page elements file for it, so citations have a box."""
    with session_scope() as s:
        run_id = s.scalar(select(Chunk.run_id))
        version = s.scalar(select(Chunk.document_version_id))
    rel = f"runs/{run_id}/elements_enriched.json"
    (storage_root / rel).parent.mkdir(parents=True, exist_ok=True)
    (storage_root / rel).write_text(json.dumps(ELEMENTS))

    def write(s):
        s.add(
            Artifact(
                id=f"{run_id}-el", run_id=run_id, document_version_id=version, kind="elements_enriched",
                relative_path=rel, mime="application/json", sha256="s", bytes=1, provenance={},
                created_at=datetime.now(UTC),
            )
        )  # fmt: skip

    write_with_retry(write)


@pytest.mark.parametrize("variant", ["e1"], indirect=True)
def test_full_flow_persists_events_citations_usage_and_snapshot(conv, storage_root):
    """AC1: events come in order, the stored text equals the deltas, the run is linked and citations carry boxes."""
    locate_elements_for_all_chunks(storage_root)
    done = ask(conv)
    seq = events(done.id)
    types = [e.event_type for e in seq]
    assert types[:2] == ["message.created", "retrieval"]
    assert types[-2:] == ["citations", "final"]
    assert types.count("delta") == len(types) - 4 > 0
    assert [e.sequence for e in seq] == list(range(1, len(seq) + 1))
    assert done.content == "".join(
        e.payload["text"] for e in seq if e.event_type == "delta"
    )
    assert done.status == "completed" and not done.abstained
    assert done.usage["answer"] == FAKE_USAGE
    assert set(done.latency_ms) == {"ttft", "retrieval", "generation", "total"}
    assert done.generation_snapshot_id
    with session_scope() as s:
        run = s.scalar(select(RetrievalRun).where(RetrievalRun.message_id == done.id))
        assert run is not None
        assert seq[-1].payload["message"]["retrieval_run_id"] == run.id
    (cite,) = citations(done.id)
    assert (cite.source_id, cite.reference_status, cite.support_status) == (
        "S1",
        "valid",
        "unverified",
    )
    assert cite.primary_page == cite.pages[0] and cite.section_path == ["Doc"]
    assert cite.bbox_frac == [
        {"element_id": "e1", "page": 1, "x0": 0.1, "y0": 0.1, "x1": 0.5, "y1": 0.5}
    ]
    assert [c["source_id"] for c in seq[-2].payload["citations"]] == ["S1"]


def test_chunk_without_located_element_has_no_boxes(conv):
    """A citation of a chunk with no source elements has empty boxes and the page from the chunk."""
    (cite,) = citations(ask(conv).id)
    assert cite.bbox_frac == [] and cite.element_refs == [] and cite.primary_page


def test_unknown_citation_id_is_a_warning_not_a_row(conv):
    """AC2: [S9] is kept only as a warning; S1 is the one stored citation."""
    done = ask(conv, "tell me [fake-cite-unknown]")
    assert [c.source_id for c in citations(done.id)] == ["S1"]
    assert [w["source_id"] for w in done.citation_warnings] == ["S9"]
    assert done.citation_warnings[0]["code"] == "unknown_source_id"


def test_model_refusal_has_no_citations(conv, monkeypatch):
    """A refusal by the model is the fixed text with no citation or warning, streamed and stored without its token, and the next question is answered."""
    done = ask(conv, "tell me [fake-refuse]")
    assert done.abstained and done.status == "completed"
    assert done.content == chat.ABSTAIN_TEXT
    assert citations(done.id) == [] and done.citation_warnings == []
    assert done.usage["answer"] == FAKE_USAGE
    deltas = [e.payload["text"] for e in events(done.id) if e.event_type == "delta"]
    assert "".join(deltas) == chat.ABSTAIN_TEXT
    with session_scope() as s:
        assert chat.message_out(s, done)["generation"]["mode"] == "model"
    # The history repeats the first question, marker included: switch the fake's trigger off.
    monkeypatch.setattr(ai, "REFUSE_MARKER", "[off]")
    following = ask(conv)
    assert not following.abstained
    assert [c.source_id for c in citations(following.id)] == ["S1"]


def test_no_evidence_abstains_without_a_model_call(env, conv, monkeypatch):
    """AC7: with every candidate over the threshold nothing is generated: fixed text, abstained, no answer usage."""

    async def boom(**_):
        raise AssertionError("the model must not be called")

    monkeypatch.setattr(chat, "generate_answer", boom)
    done = ask(conv, config_version_id=with_retrieval(env, score_threshold=0.0))
    assert done.abstained and done.status == "completed"
    assert done.content == chat.ABSTAIN_TEXT
    assert done.usage["answer"] is None and done.latency_ms["generation"] is None
    assert citations(done.id) == []
    with session_scope() as s:
        out = chat.message_out(s, done)
    assert out["generation"]["mode"] == "skipped_no_evidence"


def test_idempotent_replay_conflict_and_busy(conv):
    """AC3: the same key and body replays the stored pair; another body is 409; a pending answer blocks a new key."""
    first = body()
    user, assistant, replayed = chat.start_message(conv, first)
    assert replayed is False
    again = chat.start_message(conv, first)
    assert (again[0].id, again[1].id, again[2]) == (user.id, assistant.id, True)
    assert count(Message) == 2
    with pytest.raises(ApiError) as err:
        chat.start_message(conv, {**first, "content": "another"})
    assert (err.value.status_code, err.value.code) == (409, "idempotency_conflict")
    with pytest.raises(ApiError) as err:
        chat.start_message(conv, body())
    assert (err.value.status_code, err.value.code) == (409, "conversation_busy")


def test_title_follows_first_message(conv):
    """The default title becomes the first 60 characters of the first user message and then stays."""
    chat.start_message(conv, body("x" * 100))
    with session_scope() as s:
        assert s.get(Conversation, conv).title == "x" * 60


@pytest.mark.parametrize(("flush_ms", "expected"), [(0, "many"), (60000, 1)])
def test_delta_events_are_coalesced(conv, monkeypatch, flush_ms, expected):
    """AC4: CHAT_DELTA_FLUSH_MS=0 writes a delta per model chunk, a long window writes exactly one."""
    monkeypatch.setenv("CHAT_DELTA_FLUSH_MS", str(flush_ms))
    get_settings.cache_clear()
    deltas = [e for e in events(ask(conv).id) if e.event_type == "delta"]
    assert len(deltas) > 1 if expected == "many" else len(deltas) == expected


def test_failure_keeps_partial_text_and_retry_makes_a_new_message(conv):
    """AC5: a mid-stream failure ends failed with its error event and partial text; retry completes as a new row."""
    question = f"explain [fake-fail-once] {uuid.uuid4()}"
    failed = ask(conv, question)
    assert failed.status == "failed" and failed.error["code"] == "bad_request"
    assert failed.content.split() == ["fake", "rewrite"]
    assert events(failed.id)[-1].event_type == "error"
    new = chat.retry_message(conv, failed.id)
    assert new.id != failed.id and new.reply_to_message_id == failed.reply_to_message_id
    asyncio.run(chat.run_generation(new.id))
    assert get(new.id).status == "completed" and get(failed.id).status == "failed"
    with pytest.raises(ApiError) as err:
        chat.retry_message(conv, failed.id)  # no longer the newest attempt
    assert err.value.code == "not_retryable"


def test_missing_api_key_fails_the_message(conv, monkeypatch):
    """AC16: without a key (and no fake) the answer fails with openai_not_configured, never a hang."""
    monkeypatch.setenv("RAG_FAKE_AI", "0")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    failed = ask(conv)
    assert failed.status == "failed" and failed.error["code"] == "openai_not_configured"


@pytest.mark.parametrize("status", ["pending", "streaming"])
def test_restart_interrupts_unfinished_answers_only(conv, status):
    """AC6: startup turns a pending or streaming answer into interrupted with an error event, partial text kept."""
    done = ask(conv)
    unfinished = chat.start_message(conv, body())[1]

    def mark(s):
        s.execute(
            update(Message)
            .where(Message.id == unfinished.id)
            .values(status=status, content="partial")
        )

    write_with_retry(mark)
    chat.interrupt_streaming()
    after = get(unfinished.id)
    assert after.status == "interrupted" and after.content == "partial"
    assert events(unfinished.id)[-1].payload["code"] == "interrupted"
    assert get(done.id).status == "completed"


def test_each_message_has_its_own_snapshot_unchanged_by_later_edits(conv):
    """AC8: prompt version A then B gives two snapshots; saving a newer version later changes neither."""
    with session_scope(write=True) as s:
        prompt = create_prompt(
            s, purpose="answer", name="Mine", description=None, template=None
        )
        mine = s.scalar(
            select(PromptVersion.id).where(PromptVersion.prompt_id == prompt.id)
        )
        prompt_id = prompt.id
    a = ask(conv)
    b = ask(conv, answer_prompt_version_id=mine)
    assert a.generation_snapshot_id != b.generation_snapshot_id
    with session_scope() as s:
        before = s.get(RunSnapshot, b.generation_snapshot_id).canonical
        assert before["prompts"]["answer"]["version_id"] == mine
        assert (
            s.get(RunSnapshot, a.generation_snapshot_id).canonical["prompts"]["answer"][
                "version_id"
            ]
            != mine
        )
        template = {**before["prompts"]["answer"]["template"]}
        template["system"] += " changed"
        save_prompt(
            s, prompt_id, template=template, restore_from_version_id=None, parent_id=mine,
            note=None, expected_latest_id=mine,
        )  # fmt: skip
    with session_scope() as s:
        assert s.get(RunSnapshot, b.generation_snapshot_id).canonical == before


def test_wrong_purpose_prompt_is_422_and_writes_nothing(conv):
    """A prompt version of another purpose is refused before any row is written."""
    with session_scope() as s:
        other = s.scalar(
            select(PromptVersion.id).join(Prompt).where(Prompt.purpose == "search_text")
        )
    with pytest.raises(ApiError) as err:
        chat.start_message(conv, body(answer_prompt_version_id=other))
    assert err.value.status_code == 422 and count(Message) == 0


def test_cost_is_tokens_times_price_or_unavailable(env, conv):
    """AC9: priced models give the hand-computed total; without prices the amount is null."""
    unpriced = ask(conv)
    assert unpriced.cost["amount"] is None
    embedding = unpriced.cost["components"]["query_embedding"]["model"]

    def priced(s):
        v = s.get(ConfigVersion, env)
        models = {
            "gpt-6.2-astra": {"input_per_1m": 2.0, "output_per_1m": 8.0},
            embedding: {"input_per_1m": 1.0},
        }
        pricing = {**v.effective["pricing"], "models": models}
        return save_version(
            s, v.profile_id, effective={**v.effective, "pricing": pricing},
            note=None, parent_revision=v.revision,
        )[0].id  # fmt: skip

    done = ask(conv, config_version_id=write_with_retry(priced))
    tokens = done.usage["query_embedding"]["tokens"]
    assert (
        Decimal(done.cost["components"]["answer"]["amount"])
        == Decimal(2 * 11 + 8 * 7) / 10**6
    )
    assert Decimal(done.cost["amount"]) == Decimal(2 * 11 + 8 * 7 + tokens) / 10**6


def test_conversation_never_reads_another_knowledge_bases_records(conv, variant):
    """A record of another KB planted in this collection is never a candidate of the conversation's answers."""
    vector = FakeEmbeddings(size=variant.embedding_dimensions).embed_query(QUESTION)
    vector_store.chroma_client().get_collection(variant.collection_name).add(
        ids=["poison"], embeddings=[vector], documents=["p"],
        metadatas=[{"knowledge_base_id": "kb2", "index_variant_id": variant.id}],
    )  # fmt: skip
    done = ask(conv)
    with session_scope() as s:
        run = s.scalar(select(RetrievalRun).where(RetrievalRun.message_id == done.id))
        assert "poison" not in {c["chunk_id"] for c in run.candidates}


def test_delete_cancels_a_running_task_and_removes_everything(conv):
    """AC10: deleting cancels a [fake-slow] generation, then removes messages, events, citations and runs."""
    ask(conv)
    assert (count(Citation), count(RetrievalRun)) == (1, 1)

    async def scenario():
        slow = chat.start_message(conv, body("slow [fake-slow] [fake-markdown]"))[1]
        chat.launch(slow.id)
        await asyncio.sleep(1)
        assert slow.id in chat.tasks
        await chat.delete_conversation(conv)
        assert not chat.tasks

    asyncio.run(scenario())
    assert (
        count(Message),
        count(MessageEvent),
        count(Citation),
        count(RetrievalRun),
    ) == (0, 0, 0, 0)
