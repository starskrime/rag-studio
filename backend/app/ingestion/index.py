import asyncio
import hashlib
from datetime import UTC, datetime

import numpy as np
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.ai import FAKE_EMBEDDING_MODEL, embedding_model
from app.config import get_settings
from app.db import session_scope
from app.ingestion.pipeline import (
    STAGES,
    StageContext,
    StageError,
    StageResult,
    TransientStageError,
)
from app.ingestion.summarize import is_transient
from app.models import (
    Artifact,
    Chunk,
    Document,
    DocumentVersion,
    IndexRecord,
    SearchRepresentationRow,
)
from app.prompts import encoding_for

ENCODING = "cl100k_base"  # the tokenizer of every OpenAI embedding model
EMBEDDING_CONTEXT_TOKENS = 8191
MAX_BATCH_SIZE = 2048  # conservative request cap; the provider limit is unverified
HASH_LOOKUP_CHUNK = 500
# Every column a prepare row sets; also what a re-prepared row overwrites.
ROW_DEFAULTS = {
    "status": None,
    "reason": None,
    "representation_type": None,
    "document_json": None,
    "embedding_input_hash": None,
    "token_estimate": None,
    "vector": None,
}


def build_document(chunk: Chunk, rep, doc_ids: tuple, asset_path: str | None) -> dict:
    """{id, page_content, metadata} for one chunk; the id is the chunk id and metadata holds scalars only."""
    document_id, knowledge_base_id, version = doc_ids
    modalities = chunk.modalities or []
    optional = {
        "section": " > ".join(chunk.section_path),
        "pages": ",".join(map(str, chunk.pages)),
        "page_start": chunk.page_start,
        "page_end": chunk.page_end,
    }
    return {
        "id": chunk.id,
        "page_content": rep.search_text,
        "metadata": {
            "chunk_id": chunk.id,
            "document_id": document_id,
            "knowledge_base_id": knowledge_base_id,
            "document_version": version,
            **{k: v for k, v in optional.items() if v not in (None, "")},
            "modalities": ",".join(modalities),
            "has_image": "image" in modalities,
            "has_table": "table" in modalities,
            "has_formula": "formula" in modalities,
            "text_only": not chunk.summarization_required,
            "representation_type": rep.representation_type,
            "original_artifact_ref": asset_path or f"chunk:{chunk.id}",
            "content_hash": chunk.content_hash,
        },
    }


def embedding_spec(snapshot: dict) -> tuple[str, int | None]:
    """(model id, requested dimensions); fake mode has its own id so fake vectors are never reused as real ones."""
    model = snapshot["models"]["embedding"]
    return (
        FAKE_EMBEDDING_MODEL if get_settings().rag_fake_ai else model["id"],
        model["applied_params"]["dimensions"],
    )


def prepare_documents_stage(ctx: StageContext) -> StageResult:
    """One IndexRecord per chunk: a Document ready to embed, or a skip with its reason. All or nothing."""
    model, dimensions = embedding_spec(ctx.snapshot)
    encoding = encoding_for(ENCODING)
    with session_scope() as s:
        chunks = list(
            s.scalars(
                select(Chunk).where(Chunk.run_id == ctx.run_id).order_by(Chunk.ordinal)
            )
        )
        reps = {
            r.chunk_id: r
            for r in s.scalars(
                select(SearchRepresentationRow).where(
                    SearchRepresentationRow.run_id == ctx.run_id
                )
            )
        }
        assets = dict(
            s.execute(
                select(Artifact.id, Artifact.relative_path).where(
                    Artifact.run_id == ctx.run_id
                )
            ).all()
        )
        doc_ids = tuple(
            s.execute(
                select(
                    Document.id,
                    Document.knowledge_base_id,
                    DocumentVersion.version_number,
                )
                .join(DocumentVersion, DocumentVersion.document_id == Document.id)
                .where(DocumentVersion.id == ctx.document_version_id)
            ).one()
        )
        done = {
            r.chunk_id: r.embedding_input_hash
            for r in s.execute(
                select(IndexRecord.chunk_id, IndexRecord.embedding_input_hash).where(
                    IndexRecord.run_id == ctx.run_id, IndexRecord.status == "indexed"
                )
            )
        }
    now = datetime.now(UTC)
    rows, failed, skipped = [], [], 0
    for c in chunks:
        rep = reps.get(c.id)
        base = {
            **ROW_DEFAULTS,
            "run_id": ctx.run_id,
            "chunk_id": c.id,
            "created_at": now,
        }
        if c.status == "skipped":
            skip = c.skip_reason
        elif rep is None or rep.status == "failed":
            failed.append(c.id)
            continue
        elif rep.status == "skipped" and not rep.search_text:
            skip = rep.skip_reason
        else:
            skip = None
        if skip is not None:
            skipped += 1
            rows.append(
                {
                    **base,
                    "status": "skipped",
                    "reason": skip,
                    "representation_type": rep and rep.representation_type,
                }
            )
            continue
        digest = hashlib.sha256(
            f"{model}|{dimensions}|{rep.search_text}".encode()
        ).hexdigest()
        if done.get(c.id) != digest:
            first = c.asset_refs[0]["artifact_id"] if c.asset_refs else None
            rows.append(
                {
                    **base,
                    "status": "pending",
                    "representation_type": rep.representation_type,
                    "document_json": build_document(c, rep, doc_ids, assets.get(first)),
                    "embedding_input_hash": digest,
                    "token_estimate": len(
                        encoding.encode(rep.search_text, disallowed_special=())
                    ),
                }
            )
    if failed:
        raise StageError(
            f"{len(failed)} chunks have no usable search representation (first: "
            f"{', '.join(failed[:10])}). Retry the summarize stage, then retry this run."
        )
    eligible = len(chunks) - skipped
    if not eligible:
        raise StageError(
            "no chunk of this run has searchable text, so there is nothing to embed. "
            "Check the document and the chunking settings."
        )
    if rows:
        stmt = sqlite_insert(IndexRecord).values(rows)
        ctx.write(
            lambda s: s.execute(
                stmt.on_conflict_do_update(
                    index_elements=["run_id", "chunk_id"],
                    set_={k: stmt.excluded[k] for k in ROW_DEFAULTS},
                )
            )
        )
    return StageResult(
        counts={"eligible": eligible, "skipped": skipped, "failed": 0},
        artifact_refs=[],
    )


def embed_stage(ctx: StageContext) -> StageResult:
    """Vectors for every pending record: reused by hash, or embedded in bounded concurrent batches; each batch is stored as it returns."""
    cfg = ctx.snapshot["config"]["effective"]["embedding"]
    model, dimensions = embedding_spec(ctx.snapshot)
    settings = get_settings()
    if cfg["batch_size"] > MAX_BATCH_SIZE:
        raise StageError(
            f"embedding batch_size {cfg['batch_size']} is above the supported {MAX_BATCH_SIZE}; lower it in the configuration."
        )
    with session_scope() as s:
        pending = list(
            s.scalars(
                select(IndexRecord).where(
                    IndexRecord.run_id == ctx.run_id, IndexRecord.status == "pending"
                )
            )
        )
        hashes = sorted({r.embedding_input_hash for r in pending})
        known = {}
        for i in range(0, len(hashes), HASH_LOOKUP_CHUNK):
            known.update(
                s.execute(
                    select(IndexRecord.embedding_input_hash, IndexRecord.vector).where(
                        IndexRecord.embedding_input_hash.in_(
                            hashes[i : i + HASH_LOOKUP_CHUNK]
                        ),
                        IndexRecord.vector.is_not(None),
                    )
                ).all()
            )
    reused = [r for r in pending if r.embedding_input_hash in known]
    too_long = [
        r
        for r in pending
        if r not in reused and r.token_estimate > EMBEDDING_CONTEXT_TOKENS
    ]
    texts = {
        r.embedding_input_hash: r
        for r in pending
        if r not in reused and r not in too_long
    }
    if (
        texts
        and not settings.rag_fake_ai
        and not settings.openai_api_key.get_secret_value()
    ):
        raise StageError(
            "openai_not_configured: OPENAI_API_KEY is not set, so texts cannot be embedded. "
            "Set it in .env and retry the run."
        )

    def save(vectors: dict[str, bytes], done: int) -> None:
        def write(s) -> None:
            for digest, vector in vectors.items():
                s.execute(
                    update(IndexRecord)
                    .where(
                        IndexRecord.run_id == ctx.run_id,
                        IndexRecord.embedding_input_hash == digest,
                        IndexRecord.status == "pending",
                    )
                    .values(vector=vector, status="indexed")
                )

        ctx.write(write)
        ctx.emit(
            "chunk.progress", {"stage": "embed", "done": done, "total": len(pending)}
        )

    if too_long:
        ctx.write(
            lambda s: s.execute(
                update(IndexRecord)
                .where(
                    IndexRecord.run_id == ctx.run_id,
                    IndexRecord.chunk_id.in_([r.chunk_id for r in too_long]),
                )
                .values(status="failed", reason="exceeds_embedding_context")
            )
        )
    if reused:
        save(
            {h: known[h] for h in {r.embedding_input_hash for r in reused}}, len(reused)
        )
    items = [(h, r.document_json["page_content"]) for h, r in texts.items()]
    size = cfg["batch_size"]
    batches = [items[i : i + size] for i in range(0, len(items), size)]
    if batches:
        embedder = embedding_model(
            model,
            dimensions,
            batch_size=size,
            timeout_s=cfg["timeout_s"],
            max_retries=cfg["max_retries"],
        )
        width, done = dimensions, len(reused)

        async def run() -> None:
            nonlocal width, done
            gate = asyncio.Semaphore(cfg["concurrency"])

            async def one(batch: list[tuple[str, str]]) -> None:
                nonlocal width, done
                async with gate:
                    await asyncio.to_thread(ctx.check_cancelled)
                    vectors = await embedder.aembed_documents([t for _, t in batch])
                width = width or len(vectors[0])
                if len(vectors) != len(batch) or any(len(v) != width for v in vectors):
                    raise StageError(
                        f"the embedding provider returned vectors that do not match the expected dimension {width} "
                        "or the number of texts sent."
                    )
                done += len(batch)
                await asyncio.to_thread(
                    save,
                    {
                        h: np.asarray(v, dtype=np.float32).tobytes()
                        for (h, _), v in zip(batch, vectors, strict=True)
                    },
                    done,
                )

            await asyncio.gather(*(one(b) for b in batches))

        try:
            asyncio.run(run())
        except Exception as exc:
            if is_transient(exc):
                raise TransientStageError(f"embedding request failed: {exc}") from exc
            raise
    with session_scope() as s:
        failed = list(
            s.scalars(
                select(IndexRecord.chunk_id).where(
                    IndexRecord.run_id == ctx.run_id, IndexRecord.status == "failed"
                )
            )
        )
    if failed:
        raise StageError(
            f"{len(failed)} chunks exceed the embedding context of {EMBEDDING_CONTEXT_TOKENS} tokens "
            f"(first: {', '.join(failed[:10])}); re-chunk with a smaller size."
        )
    return StageResult(
        counts={
            "texts": len(items),
            "batches": len(batches),
            "reused": len(reused),
            "tokens_estimated": sum(r.token_estimate for r in texts.values()),
        },
        artifact_refs=[],
    )


STAGES["prepare_documents"] = prepare_documents_stage
STAGES["embed"] = embed_stage
