"""The `prepare_documents` and `embed` stages over canned chunks and representations. No network, counting embedders."""

import asyncio
import uuid
from datetime import UTC, datetime

import httpx
import openai
import pytest
from langchain_core.embeddings import Embeddings
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.ingestion import index, pipeline
from app.ingestion.pipeline import StageResult
from app.local_models import model_dir
from app.models import (
    Chunk,
    ConfigVersion,
    IndexRecord,
    LocalEmbeddingModel,
    PipelineRun,
    RunSnapshot,
    SearchRepresentationRow,
    StageExecution,
)
from app.pipeline_config import save_version


class Counting(Embeddings):
    """Records batch sizes and peak concurrency; `fail_call` raises a connection error on that call number."""

    def __init__(self, dim=1536, fail_call=None):
        self.dim, self.fail_call = dim, fail_call
        self.batches: list[list[str]] = []
        self.inflight = self.peak = 0

    def embed_documents(self, texts):
        raise NotImplementedError

    def embed_query(self, text):
        raise NotImplementedError

    async def aembed_documents(self, texts):
        self.batches.append(list(texts))
        self.inflight += 1
        self.peak = max(self.peak, self.inflight)
        await asyncio.sleep(0.01)
        self.inflight -= 1
        if len(self.batches) == self.fail_call:
            raise openai.APIConnectionError(request=httpx.Request("POST", "http://x"))
        return [[float(len(t) % 7 + 1)] * self.dim for t in texts]


@pytest.fixture
def embedder(monkeypatch):
    """A counting embedder behind `index.embedding_model`, with an API key present and instant backoff."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("PIPELINE_BACKOFF_BASE_S", "0.01")
    get_settings.cache_clear()
    stub = Counting()
    monkeypatch.setattr(index, "embedding_model", lambda *a, **k: stub)
    return stub


def text_chunk(text, **rep):
    """(chunk values, representation values) of a text-only chunk, overridable per field."""
    return {"original_text": text}, {
        "status": "skipped", "skip_reason": "text_only", "search_text": text,
        "representation_type": "original_text", **rep,
    }  # fmt: skip


def with_embedding(env: str, **fields) -> str:
    """A saved config version whose embedding group has `fields` changed."""

    def save(s):
        v = s.get(ConfigVersion, env)
        eff = {**v.effective, "embedding": {**v.effective["embedding"], **fields}}
        return save_version(
            s, v.profile_id, effective=eff, note=None, parent_revision=v.revision
        )[0].id

    return write_with_retry(save)


def chunk_id(run_id: str, i: int) -> str:
    """The uuid id `seed_run` gives chunk i, as chunk_id makes them."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{run_id}-c{i}"))


def seed_run(
    env, specs, monkeypatch, key="k", version="v0", stages=None, **launch
) -> str:
    """Run a pipeline of stub `partition` (chunks plus representations) then `stages` (default: the real prepare and embed)."""

    def partition(ctx):
        now = datetime.now(UTC)
        rows = []
        for i, (chunk, rep) in enumerate(specs):
            cid = chunk_id(ctx.run_id, i)
            rows.append(
                Chunk(
                    **{
                        "id": cid, "run_id": ctx.run_id,
                        "document_version_id": ctx.document_version_id, "ordinal": i,
                        "strategy": "title", "section_title": None, "section_path": ["Doc"],
                        "original_text": "", "pages": [1], "page_start": 1, "page_end": 1,
                        "source_elements": [], "asset_refs": [], "table_html": None,
                        "bboxes": [], "association": [], "content_hash": f"h{i}",
                        "params": {}, "modalities": ["text"],
                        "summarization_required": False, "status": "classified",
                        "created_at": now, **chunk,
                    }
                )
            )  # fmt: skip
            rows.append(
                SearchRepresentationRow(
                    **{
                        "chunk_id": cid, "run_id": ctx.run_id, "skip_reason": None,
                        "search_text": None, "formula_transcriptions": [], "warnings": [],
                        "schema_version": 1, "attempt": 1, "cache_key": "", "cache_hit": False,
                        "created_at": now, "updated_at": now, **rep,
                    }
                )
            )  # fmt: skip
        ctx.write(lambda s: s.add_all(rows))
        return StageResult(counts={}, artifact_refs=[])

    monkeypatch.setattr(
        pipeline,
        "STAGES",
        {
            "partition": partition,
            **(
                stages
                or {
                    "prepare_documents": index.prepare_documents_stage,
                    "embed": index.embed_stage,
                }
            ),
        },
    )
    run_id = pipeline.launch_run(
        document_version_id=version,
        config_version_id=launch.pop("config", env),
        idempotency_key=key,
        **launch,
    )[0].id
    pipeline.run_pipeline_task(run_id)
    return run_id


def records(run_id) -> list[IndexRecord]:
    with session_scope() as s:
        return list(
            s.scalars(
                select(IndexRecord)
                .join(Chunk, Chunk.id == IndexRecord.chunk_id)
                .where(IndexRecord.run_id == run_id)
                .order_by(Chunk.ordinal)
            )
        )


def stage_of(run_id, name) -> StageExecution:
    """The latest execution row of a stage."""
    with session_scope() as s:
        return s.scalars(
            select(StageExecution)
            .where(StageExecution.run_id == run_id, StageExecution.stage == name)
            .order_by(StageExecution.attempt.desc())
        ).first()


def test_failed_multimodal_chunk_fails_prepare_and_lists_id(env, embedder, monkeypatch):
    """AC2: one failed representation fails prepare with the chunk id and writes nothing; a fixed T10 retry passes."""
    specs = [
        text_chunk("fine"),
        (
            {"modalities": ["text", "image"], "summarization_required": True},
            {"status": "failed", "representation_type": "ai_search_text"},
        ),
    ]
    run_id = seed_run(env, specs, monkeypatch)
    stage = stage_of(run_id, "prepare_documents")
    assert stage.status == "failed" and chunk_id(run_id, 1) in stage.error["message"]
    assert records(run_id) == []
    with session_scope(write=True) as s:
        rep = s.scalars(
            select(SearchRepresentationRow).where(
                SearchRepresentationRow.chunk_id == chunk_id(run_id, 1)
            )
        ).one()
        rep.status, rep.search_text = "completed", "a chart of sales"
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    assert stage_of(run_id, "prepare_documents").status == "completed"
    assert [r.status for r in records(run_id)] == ["indexed", "indexed"]


def test_prepare_skips_empty_and_counts(env, embedder, monkeypatch):
    """Skipped chunks and empty representations become skipped rows with a reason; counts add up."""
    specs = [
        text_chunk("keep <|endoftext|> me"),
        text_chunk("", search_text=None, skip_reason="empty"),
        (
            {"status": "skipped", "skip_reason": "no_content"},
            {"status": "skipped", "representation_type": "original_text"},
        ),
    ]
    run_id = seed_run(env, specs, monkeypatch)
    assert stage_of(run_id, "prepare_documents").counts == {
        "eligible": 1,
        "skipped": 2,
        "failed": 0,
    }
    assert [(r.status, r.reason) for r in records(run_id)] == [
        ("indexed", None),
        ("skipped", "empty"),
        ("skipped", "no_content"),
    ]


def test_prepare_with_nothing_eligible_fails_with_a_next_step(
    env, embedder, monkeypatch
):
    """Zero eligible chunks fails the stage with an actionable message instead of an empty index."""
    run_id = seed_run(
        env, [text_chunk("", search_text=None, skip_reason="empty")], monkeypatch
    )
    stage = stage_of(run_id, "prepare_documents")
    assert stage.status == "failed" and "no chunk" in stage.error["message"]


def test_embed_stores_100_vectors_and_estimated_usage(env, embedder, monkeypatch):
    """AC3: 100 chunks give 100 stored 1536-float vectors in 4 batches of 32 and estimated, never provider, tokens."""
    cfg = with_embedding(env, batch_size=32, concurrency=2)
    specs = [text_chunk(f"chunk number {i}") for i in range(100)]
    run_id = seed_run(env, specs, monkeypatch, config=cfg)
    rows = records(run_id)
    assert {r.status for r in rows} == {"indexed"}
    assert {len(r.vector) // 4 for r in rows} == {1536}
    counts = stage_of(run_id, "embed").counts
    assert (counts["texts"], counts["batches"], counts["reused"]) == (100, 4, 0)
    assert counts["tokens_estimated"] == sum(r.token_estimate for r in rows) > 0
    assert "usage" not in counts
    assert sorted(len(b) for b in embedder.batches) == [4, 32, 32, 32]
    assert embedder.peak <= 2


def test_embed_reuses_identical_hash_without_calls(env, embedder, monkeypatch):
    """The same texts under the same settings in a later run reuse stored vectors and call nothing."""
    specs = [text_chunk(f"t{i}") for i in range(3)]
    first = seed_run(env, specs, monkeypatch)
    embedder.batches.clear()
    second = seed_run(env, specs, monkeypatch, key="k2", version="v1")
    assert embedder.batches == []
    assert stage_of(second, "embed").counts["reused"] == 3
    assert [r.vector for r in records(second)] == [r.vector for r in records(first)]


def test_embed_resumes_after_partial_batches(env, embedder, monkeypatch):
    """A transient failure on batch 3 keeps batches 1 and 2; the retry sends only the remaining texts."""
    embedder.fail_call = 3
    cfg = with_embedding(env, batch_size=2, concurrency=1)
    specs = [text_chunk(f"t{i}") for i in range(6)]
    run_id = seed_run(env, specs, monkeypatch, config=cfg)
    assert stage_of(run_id, "embed").status == "completed"
    batches = embedder.batches
    sent = {t for b in batches for t in b}
    assert len(batches) == 4 and batches[2] == batches[3]
    assert sent == {f"t{i}" for i in range(6)}
    assert {r.status for r in records(run_id)} == {"indexed"}


def test_embed_over_context_chunk_fails_without_truncation(env, embedder, monkeypatch):
    """A text over 8191 estimated tokens fails its record with a reason; the rest are stored, the stage fails."""
    specs = [text_chunk("ok"), text_chunk("word " * 9000)]
    run_id = seed_run(env, specs, monkeypatch)
    assert [(r.status, r.reason) for r in records(run_id)] == [
        ("indexed", None),
        ("failed", "exceeds_embedding_context"),
    ]
    stage = stage_of(run_id, "embed")
    assert stage.status == "failed" and chunk_id(run_id, 1) in stage.error["message"]
    assert [t for b in embedder.batches for t in b] == ["ok"]


def test_embed_without_key_fails_openai_not_configured(env, monkeypatch):
    """AC15: no key and no fake mode fails with openai_not_configured before any call."""
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("RAG_FAKE_AI", "false")
    get_settings.cache_clear()
    stub = Counting()
    monkeypatch.setattr(index, "embedding_model", lambda *a, **k: stub)
    run_id = seed_run(env, [text_chunk("a")], monkeypatch)
    stage = stage_of(run_id, "embed")
    assert (
        stage.status == "failed" and "openai_not_configured" in stage.error["message"]
    )
    assert stub.batches == []


def test_embed_dimension_mismatch_is_a_stage_error(env, embedder, monkeypatch):
    """A provider answer whose length differs from the configured dimensions fails the stage."""
    cfg = with_embedding(env, dimensions=64)
    run_id = seed_run(env, [text_chunk("a")], monkeypatch, config=cfg)
    stage = stage_of(run_id, "embed")
    assert stage.status == "failed" and "dimension" in stage.error["message"]
    assert records(run_id)[0].status == "pending"


SHA = "a" * 40


@pytest.fixture
def local_model(env, tmp_path, monkeypatch):
    """A ready local model (10-token limit, whitespace tokenizer) behind a counting stub, TEI running, no OpenAI key."""
    from tokenizers import Tokenizer, models, pre_tokenizers

    monkeypatch.setenv("HF_MODELS_DIR", str(tmp_path / "hf"))
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("RAG_FAKE_AI", "false")
    get_settings.cache_clear()
    tok = Tokenizer(models.WordLevel({"[UNK]": 0}, unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    model_dir("org/name", SHA).mkdir(parents=True)
    tok.save(str(model_dir("org/name", SHA) / "tokenizer.json"))
    row = LocalEmbeddingModel(
        repo_id="org/name", revision=SHA, catalog_id="hf:org/name@aaaaaaa",
        dimensions=384, max_input_tokens=10, query_prefix="query: ",
        document_prefix="passage: ", license=None, size_bytes=1, status="ready",
    )  # fmt: skip
    write_with_retry(lambda s: s.add(row))
    stub = Counting(dim=384)
    monkeypatch.setattr(index, "embedding_model", lambda *a, **k: stub)
    monkeypatch.setattr(index, "tei_problem", lambda caps: None)
    return with_embedding(env, model="hf:org/name@aaaaaaa", dimensions=None), stub


def test_local_run_prefixes_documents_and_skips_oversize(env, local_model, monkeypatch):
    """A local model needs no OpenAI key, embeds with the document prefix and skips (not fails) a chunk over its token limit."""
    cfg, stub = local_model
    specs = [text_chunk("ok"), text_chunk("word " * 20)]
    run_id = seed_run(env, specs, monkeypatch, config=cfg)
    assert stage_of(run_id, "embed").status == "completed"
    assert [(r.status, r.reason) for r in records(run_id)] == [
        ("indexed", None),
        ("skipped", "exceeds_embedding_context"),
    ]
    assert stub.batches == [["passage: ok"]]


def test_local_run_snapshot_pins_revision_without_token(env, local_model, monkeypatch):
    """The run snapshot records the model's repo and revision from the catalog and carries no HF token."""
    monkeypatch.setenv("HF_TOKEN", "hf_secret")
    get_settings.cache_clear()
    run_id = seed_run(env, [text_chunk("ok")], monkeypatch, config=local_model[0])
    with session_scope() as s:
        snap = s.get(RunSnapshot, s.get(PipelineRun, run_id).snapshot_id).canonical
    caps = snap["models"]["embedding"]["capabilities"]
    assert (caps["repo_id"], caps["revision"]) == ("org/name", SHA)
    assert "hf_secret" not in str(snap)


def test_local_run_without_running_model_fails_unavailable(
    env, local_model, monkeypatch
):
    """When TEI does not serve the model, the embed stage fails with local_embeddings_unavailable and embeds nothing."""
    cfg, stub = local_model
    monkeypatch.setattr(index, "tei_problem", lambda caps: "Start org/name@aaaaaaa")
    run_id = seed_run(env, [text_chunk("ok")], monkeypatch, config=cfg)
    stage = stage_of(run_id, "embed")
    assert stage.status == "failed"
    assert (
        "local_embeddings_unavailable: Start org/name@aaaaaaa" in stage.error["message"]
    )
    assert stub.batches == []
