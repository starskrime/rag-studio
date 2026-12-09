import asyncio
import hashlib
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import numpy as np
import tiktoken
from langchain_core.documents import Document as LCDocument
from langchain_core.embeddings import Embeddings
from sqlalchemy import func, select, tuple_, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.ai import FAKE_EMBEDDING_MODEL, connection_error, embedding_model
from app.canonical import canonical_hash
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
from app.local_models import count_tokens, local_problem, model_dir
from app.models import (
    Artifact,
    Chunk,
    Document,
    DocumentVersion,
    IndexRecord,
    IndexVariant,
    IndexVariantDocument,
    KbChatSelection,
    PipelineRun,
    SearchRepresentationRow,
    StageExecution,
)
from app.pipeline_config import estimate_cost
from app.prompts import encoding_for
from app.vector_store import chroma_client, chroma_store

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
    if model.startswith("hf:"):
        caps = ctx.snapshot["models"]["embedding"]["capabilities"]
        # Checked here, where the router is first called, so a down router or a legacy row gets the actionable message.
        if problem := local_problem(caps):
            raise StageError(f"local_embeddings_unavailable: {problem}")
        router_id = model_dir(caps["repo_id"], caps["revision"]).name

        # The router's own tokenizer, with the document prefix and special tokens, is what it embeds.
        # ponytail: one /tokenize call per chunk, batch them if a large document makes this slow.
        def count(text: str) -> int:
            return count_tokens(router_id, caps["document_prefix"] + text)
    else:
        encoding = encoding_for(ENCODING)

        def count(text: str) -> int:
            return len(encoding.encode(text, disallowed_special=()))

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
                    "token_estimate": count(rep.search_text),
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
    local = model.startswith("hf:")
    conn = model.startswith("conn:")
    caps = ctx.snapshot["models"]["embedding"]["capabilities"] if local or conn else {}
    limit = caps["max_input_tokens"] if local or conn else EMBEDDING_CONTEXT_TOKENS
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
    rest = [r for r in pending if r.embedding_input_hash not in known]
    too_long = [r for r in rest if r.token_estimate > limit]
    texts = {r.embedding_input_hash: r for r in rest if r.token_estimate <= limit}
    if (
        texts
        and not local
        and not conn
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
                # A model with a declared max input (the local router, a connection) skips what it cannot read whole; OpenAI fails the run.
                .values(
                    status="skipped" if local or conn else "failed",
                    reason="exceeds_embedding_context",
                )
            )
        )
    if reused:
        save(
            {h: known[h] for h in {r.embedding_input_hash for r in reused}}, len(reused)
        )
    prefix = caps["document_prefix"] if local else ""
    items = [(h, prefix + r.document_json["page_content"]) for h, r in texts.items()]
    size = cfg["batch_size"]
    batches = [items[i : i + size] for i in range(0, len(items), size)]
    if batches:
        if local and (problem := local_problem(caps)):
            raise StageError(f"local_embeddings_unavailable: {problem}")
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
            if conn and (error := connection_error(exc)):
                raise StageError(error[1]) from exc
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
            f"{len(failed)} chunks exceed the embedding context of {limit} tokens "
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


class StoredVectors(Embeddings):
    """Hands Chroma the vectors already stored in index_records, looked up by text. It has no provider
    client, so indexing (and a carry-forward) cannot embed anything."""

    def __init__(self, vectors: dict[str, list[float]]):
        self.vectors = vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.vectors[t] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        raise NotImplementedError("StoredVectors serves stored document vectors only")


def validation_report(variant, expected: dict[str, bool], found: dict) -> dict:
    """Compare what the variant should hold with what Chroma holds. `expected` maps chunk id to whether its
    parent chunk and document are still part of the variant; `found` is {count, space, items: {id: (dimension, metadata)}}."""
    items = found["items"]
    missing = sorted(expected.keys() - items.keys())
    extra = sorted(items.keys() - expected.keys())
    bad_dimension = sorted(
        i for i, (d, _) in items.items() if d != variant.embedding_dimensions
    )
    bad_owner = sorted(
        i
        for i, (_, m) in items.items()
        if m.get("knowledge_base_id") != variant.knowledge_base_id
        or m.get("index_variant_id") != variant.id
    )
    dangling = sorted(i for i, ok in expected.items() if not ok)
    problems = [
        f"{len(ids)} ids {label}: {', '.join(ids[:20])}"
        for label, ids in (
            ("missing from the collection", missing),
            ("unexpected in the collection", extra),
            ("with the wrong vector dimension", bad_dimension),
            ("with another knowledge base or variant in their metadata", bad_owner),
            ("whose parent chunk or document is not part of the variant", dangling),
        )
        if ids
    ]
    count_ok = found["count"] == len(expected)
    if not count_ok:
        problems.append(
            f"the collection holds {found['count']} records, expected {len(expected)}"
        )
    config_ok = found["space"] == variant.distance_metric
    if not config_ok:
        problems.append(
            f"the collection space is {found['space']}, the variant needs {variant.distance_metric}"
        )
    return {
        "expected": len(expected),
        "found": found["count"],
        "dimension_ok": not bad_dimension,
        "ids_ok": not missing and not extra and count_ok,
        "parents_ok": not dangling,
        "kb_ok": not bad_owner,
        "config_ok": config_ok,
        "problems": problems,
    }


def index_stage(ctx: StageContext) -> StageResult:
    """Upsert the run's stored documents and vectors into the variant's own Chroma collection."""
    snapshot = ctx.snapshot
    cfg = snapshot["config"]["effective"]

    def open_variant(s) -> tuple[str, str | None]:
        """The variant row of this run (created or revived) and, when another run is building the same index, its id."""
        variant = s.scalar(
            select(IndexVariant).where(IndexVariant.created_by_run_id == ctx.run_id)
        )
        kb_id = s.scalar(
            select(Document.knowledge_base_id)
            .join(DocumentVersion, DocumentVersion.document_id == Document.id)
            .where(DocumentVersion.id == ctx.document_version_id)
        )
        key = snapshot["index_variant_key"]
        busy = s.scalar(
            select(IndexVariant.id).where(
                IndexVariant.knowledge_base_id == kb_id,
                IndexVariant.index_variant_key == key,
                IndexVariant.status == "building",
                IndexVariant.created_by_run_id.is_distinct_from(ctx.run_id),
            )
        )
        if busy:
            return "", busy
        if variant:
            if variant.status == "purged":
                raise StageError("variant purged; reprocess the document")
            if variant.status == "failed":
                variant.status = "building"
            return variant.id, None
        model, dimensions = embedding_spec(snapshot)
        # The newest ready variant of the same index is carried forward, minus other versions of this document.
        base = s.scalar(
            select(IndexVariant)
            .where(
                IndexVariant.knowledge_base_id == kb_id,
                IndexVariant.index_variant_key == key,
                IndexVariant.status == "ready",
            )
            .order_by(IndexVariant.published_at.desc())
        )
        document_id = s.scalar(
            select(DocumentVersion.document_id).where(
                DocumentVersion.id == ctx.document_version_id
            )
        )
        members = [(ctx.document_version_id, ctx.run_id)]  # (document version, run)
        if base:
            members += s.execute(
                select(
                    IndexVariantDocument.document_version_id,
                    IndexVariantDocument.run_id,
                )
                .join(
                    DocumentVersion,
                    DocumentVersion.id == IndexVariantDocument.document_version_id,
                )
                .where(
                    IndexVariantDocument.variant_id == base.id,
                    IndexVariantDocument.removed_at.is_(None),
                    DocumentVersion.document_id != document_id,
                )
            ).all()
        run_of = dict(members)
        manifest = sorted(
            (
                {
                    "document_id": d.id,
                    "document_version_id": v,
                    "checksum": d.checksum,
                    "filename": d.filename,
                    "run_id": run_of[v],
                }
                for d, v in s.execute(
                    select(Document, DocumentVersion.id)
                    .join(DocumentVersion, DocumentVersion.document_id == Document.id)
                    .where(DocumentVersion.id.in_(run_of))
                )
            ),
            key=lambda m: m["document_version_id"],
        )
        embed_counts = s.scalar(
            select(StageExecution.counts)
            .where(
                StageExecution.run_id == ctx.run_id,
                StageExecution.stage == "embed",
                StageExecution.status == "completed",
            )
            .order_by(StageExecution.attempt.desc())
        )
        cost = estimate_cost(
            snapshot["pricing"],
            snapshot["models"]["embedding"]["id"],
            embed_counts["tokens_estimated"],
        )
        vector_index = cfg["vector_index"]
        variant = IndexVariant(
            id=str(uuid4()),
            knowledge_base_id=kb_id,
            index_variant_key=key,
            revision=(
                s.scalar(
                    select(func.max(IndexVariant.revision)).where(
                        IndexVariant.knowledge_base_id == kb_id
                    )
                )
                or 0
            )
            + 1,
            diagnostic=bool(snapshot["diagnostic"]),
            ingestion_snapshot_id=s.get(PipelineRun, ctx.run_id).snapshot_id,
            created_by_run_id=ctx.run_id,
            base_variant_id=base.id if base else None,
            source_manifest=manifest,
            source_manifest_hash=canonical_hash(
                sorted(m["checksum"] for m in manifest)
            ),
            status="building",
            embedding_model=model,
            embedding_dimensions=s.scalar(
                select(func.length(IndexRecord.vector)).where(
                    IndexRecord.run_id == ctx.run_id, IndexRecord.status == "indexed"
                )
            )
            // 4,
            distance_metric=vector_index["distance_metric"],
            embedding_params={
                **cfg["embedding"],
                "dimensions": dimensions,
                "encoding_name": ENCODING,
                "tiktoken_version": tiktoken.__version__,
                "hnsw": {
                    k: vector_index[k]
                    for k in ("ef_construction", "max_neighbors", "ef_search")
                },
            },
            usage={
                "tokens_estimated": embed_counts["tokens_estimated"],
                "estimated": True,
                "requests": embed_counts["batches"],
                "reused_count": embed_counts["reused"],
                "cost": None if cost is None else str(cost),
                "currency": snapshot["pricing"]["currency"],
            },
            created_at=datetime.now(UTC),
        )
        variant.collection_name = f"idx_{variant.id}"
        s.add(variant)
        s.flush()
        s.add_all(
            IndexVariantDocument(
                variant_id=variant.id, document_version_id=version, run_id=run_id
            )
            for version, run_id in members
        )
        return variant.id, None

    opened = ctx.write(open_variant)
    if not opened:
        raise InterruptedError  # a newer attempt owns the run
    variant_id, busy = opened
    if busy:
        raise TransientStageError(
            f"variant_busy: variant {busy} of this knowledge base is still being built with the same settings."
        )
    with session_scope() as s:
        variant = s.get(IndexVariant, variant_id)
        run_ids = list(
            s.scalars(
                select(IndexVariantDocument.run_id).where(
                    IndexVariantDocument.variant_id == variant_id,
                    IndexVariantDocument.removed_at.is_(None),
                )
            )
        )
        indexed = (IndexRecord.run_id.in_(run_ids), IndexRecord.status == "indexed")
        total = s.scalar(select(func.count()).select_from(IndexRecord).where(*indexed))
    try:
        client = chroma_client()
        chroma_store(variant, StoredVectors({}))  # creates the collection when missing
        existing = client.get_collection(variant.collection_name)
        space = existing.configuration["hnsw"]["space"]
        if space != variant.distance_metric:
            raise StageError(
                f"collection {variant.collection_name} already exists with space {space}, "
                f"the variant needs {variant.distance_metric}; purge it or reprocess."
            )
        if (
            existing.count()
            and (dimension := len(existing.peek(1)["embeddings"][0]))
            != variant.embedding_dimensions
        ):
            raise StageError(
                f"collection {variant.collection_name} already holds {dimension}-dimensional vectors, "
                f"the variant needs {variant.embedding_dimensions}; purge it or reprocess."
            )
        size = min(client.get_max_batch_size(), 1000)
        # keyset paging: a concurrent delete cannot skip a page
        last, done = ("", ""), 0
        while True:
            ctx.check_cancelled()
            with session_scope() as s:
                keyed = s.execute(
                    select(
                        IndexRecord.run_id,
                        IndexRecord.chunk_id,
                        IndexRecord.document_json,
                        IndexRecord.vector,
                    )
                    .where(
                        *indexed,
                        tuple_(IndexRecord.run_id, IndexRecord.chunk_id) > last,
                    )
                    .order_by(IndexRecord.run_id, IndexRecord.chunk_id)
                    .limit(size)
                ).all()
            if not keyed:
                break
            last, done = (keyed[-1].run_id, keyed[-1].chunk_id), done + len(keyed)
            rows = [(r.document_json, r.vector) for r in keyed]
            docs = [
                LCDocument(
                    page_content=d["page_content"],
                    metadata={
                        **d["metadata"],
                        "index_variant_id": variant.id,
                        "index_version": f"v{variant.revision}",
                    },
                )
                for d, _ in rows
            ]
            vectors = {
                d["page_content"]: np.frombuffer(v, dtype=np.float32).tolist()
                for d, v in rows
            }
            chroma_store(variant, StoredVectors(vectors)).add_documents(
                docs, ids=[d["id"] for d, _ in rows]
            )
            ctx.emit(
                "chunk.progress",
                {
                    "stage": "index",
                    "done": done,
                    "total": total,
                },
            )
    except httpx.TransportError as exc:
        raise TransientStageError(f"vector store unreachable: {exc}") from exc
    return StageResult(counts={"upserted": total}, artifact_refs=[])


def validate_stage(ctx: StageContext) -> StageResult:
    """Check the collection against SQLite; publish the variant only when every check passes."""
    with session_scope() as s:
        variant = s.scalar(
            select(IndexVariant).where(IndexVariant.created_by_run_id == ctx.run_id)
        )
        members = dict(
            s.execute(
                select(
                    IndexVariantDocument.run_id,
                    IndexVariantDocument.document_version_id,
                ).where(
                    IndexVariantDocument.variant_id == variant.id,
                    IndexVariantDocument.removed_at.is_(None),
                )
            ).all()
        )
        expected = {
            chunk_id: version in members.values()
            for chunk_id, version in s.execute(
                select(IndexRecord.chunk_id, Chunk.document_version_id)
                .outerjoin(Chunk, Chunk.id == IndexRecord.chunk_id)
                .where(IndexRecord.run_id.in_(members), IndexRecord.status == "indexed")
            )
        }
    try:
        collection = chroma_client().get_collection(variant.collection_name)
        count = collection.count()
        items = {}
        for offset in range(0, count, 1000):
            page = collection.get(
                limit=1000, offset=offset, include=["embeddings", "metadatas"]
            )
            items.update(
                {
                    i: (len(e), m)
                    for i, e, m in zip(
                        page["ids"], page["embeddings"], page["metadatas"], strict=True
                    )
                }
            )
        space = collection.configuration["hnsw"]["space"]
    except httpx.TransportError as exc:
        raise TransientStageError(f"vector store unreachable: {exc}") from exc
    report = validation_report(
        variant, expected, {"count": count, "space": space, "items": items}
    )

    def publish(s) -> None:
        now = datetime.now(UTC)
        row = s.get(IndexVariant, variant.id)
        if row.status != "building":
            raise StageError(
                f"variant is {row.status}, not building; nothing published"
            )
        row.status, row.published_at, row.validation_report = "ready", now, report
        selection = s.get(KbChatSelection, row.knowledge_base_id)
        if row.diagnostic:
            return
        if selection is None:
            s.add(
                KbChatSelection(
                    knowledge_base_id=row.knowledge_base_id,
                    index_variant_id=row.id,
                    selected_by="auto",
                    updated_at=now,
                )
            )
        elif (
            selection.selected_by == "auto"
            and selection.index_variant_id == row.base_variant_id
        ):
            selection.index_variant_id, selection.updated_at = row.id, now

    if report["problems"]:
        ctx.write(
            lambda s: s.execute(
                update(IndexVariant)
                .where(IndexVariant.id == variant.id, IndexVariant.status == "building")
                .values(status="failed", validation_report=report)
            )
        )
        raise StageError(
            "index validation failed: " + "; ".join(report["problems"][:3])
        )
    ctx.write(publish)
    return StageResult(
        counts={
            k: report[k]
            for k in ("expected", "found", "dimension_ok", "ids_ok", "parents_ok")
        },
        artifact_refs=[],
    )


STAGES.setdefault("prepare_documents", prepare_documents_stage)
STAGES.setdefault("embed", embed_stage)
STAGES.setdefault("index", index_stage)
STAGES.setdefault("validate", validate_stage)
