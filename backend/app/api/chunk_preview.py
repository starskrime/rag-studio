import json
from collections import Counter

import tiktoken
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.canonical import canonical_hash
from app.db import session_scope
from app.errors import ApiError
from app.ingestion.chunk import (
    asset_map,
    build_chunks,
    chunk_params,
    classify_chunk,
    coverage,
    load_enriched,
)
from app.ingestion.index import ENCODING
from app.ingestion.partition import partition_inputs
from app.models import (
    Artifact,
    DocumentVersion,
    PartitionSample,
    PipelineRun,
    RunSnapshot,
)
from app.pipeline_config import not_found, resolve_effective
from app.storage import sample_elements_file

router = APIRouter(tags=["chunking"])

BINS = 10
PREVIEW_CHARS = 300


class PreviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_version_id: str
    config_version_id: str | None = None
    partition: dict | None = None
    chunking: dict | None = None
    visual_association: dict | None = None
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0)


class ChunkOut(BaseModel):
    ordinal: int
    status: str
    skip_reason: str | None
    section_title: str | None
    section_path: list[str]
    pages: list[int]
    chars: int
    tokens: int | None
    preview: str
    modalities: list[str]
    summarization_required: bool
    source_elements: list[dict]
    asset_refs: list[dict]
    table_html: str | None
    association: list[dict]


class PreviewOut(BaseModel):
    strategy: str
    effective_params: dict
    tokenizer: str | None
    library_versions: dict
    chunk_count: int
    skipped: int
    planned: dict
    distribution: dict
    modality_counts: dict
    visual_elements: dict
    dropped: int
    source: dict
    chunks: list[ChunkOut]
    total: int
    limit: int
    offset: int


@router.post("/chunk-preview")
def chunk_preview(body: PreviewIn) -> PreviewOut:
    """Chunk and classify the stored partition in memory with the given settings; writes nothing."""
    with session_scope() as session:
        if session.get(DocumentVersion, body.document_version_id) is None:
            raise not_found("The document version")
        effective = resolve_effective(
            session,
            body.config_version_id,
            {
                "partition": body.partition,
                "chunking": body.chunking,
                "visual_association": body.visual_association,
            },
        )
        wanted = canonical_hash(partition_inputs(effective))
        candidates = session.execute(
            select(PipelineRun.id, RunSnapshot.canonical)
            .join(RunSnapshot, RunSnapshot.id == PipelineRun.snapshot_id)
            .join(Artifact, Artifact.run_id == PipelineRun.id)
            .where(
                PipelineRun.document_version_id == body.document_version_id,
                Artifact.kind == "elements_enriched",
            )
            .order_by(Artifact.created_at.desc())
        ).all()
        run_id = next(
            (
                rid
                for rid, canonical in candidates
                if canonical_hash(partition_inputs(canonical["config"]["effective"]))
                == wanted
            ),
            None,
        )
        # A full run is the real partition and wins; a finished sample is the fallback.
        sample = session.scalar(
            select(PartitionSample).where(
                PartitionSample.document_version_id == body.document_version_id,
                PartitionSample.inputs_hash == wanted,
                PartitionSample.status == "completed",
            )
        )
        if run_id is None and sample is not None:
            sample_file = sample_elements_file(
                session.get(DocumentVersion, body.document_version_id), wanted
            )
            source = {
                "kind": "sample",
                "pages_sampled": sample.pages_sampled,
                "page_count": sample.page_count,
            }
    if run_id is not None:
        artifacts, _, elements = load_enriched(run_id)
        source = {"kind": "run", "pages_sampled": None, "page_count": None}
    elif sample is not None:
        artifacts, elements = [], json.loads(sample_file.read_text())["elements"]
    else:
        raise ApiError(
            "partition_required",
            "Preview needs a partition: start a sample partition or a run with these partition settings",
            409,
            {
                "document_version_id": body.document_version_id,
                "partition_config_hash": wanted,
            },
        )

    chunking, visual = effective["chunking"], effective["visual_association"]
    drafts = build_chunks(elements, asset_map(artifacts), chunking, visual)
    report = coverage(elements, drafts)
    by_id = {e["element_id"]: e for e in elements}
    tokens = chunking["strategy"] == "count" and chunking["count_unit"] == "token"
    encoding = tiktoken.get_encoding(chunking.get("tokenizer", ENCODING))
    chunks = []
    for d in drafts:
        modalities, required, _ = classify_chunk(
            [r.element_id for r in d.source_elements],
            d.asset_refs,
            d.status == "skipped",
            by_id,
        )
        chunks.append(
            ChunkOut(
                **d.model_dump(
                    include={
                        "ordinal",
                        "status",
                        "skip_reason",
                        "section_title",
                        "section_path",
                        "pages",
                        "table_html",
                        "association",
                    }
                ),
                chars=len(d.original_text),
                tokens=len(encoding.encode(d.original_text)) if tokens else None,
                preview=d.original_text[:PREVIEW_CHARS],
                modalities=modalities,
                summarization_required=required,
                source_elements=[r.model_dump() for r in d.source_elements],
                asset_refs=[
                    {**a, "url": f"/api/v1/artifacts/{a['artifact_id']}"}
                    for a in d.asset_refs
                ],
            )
        )
    live = [c for c in chunks if c.status != "skipped"]
    sizes = [c.tokens if tokens else c.chars for c in live]
    lo, hi = min(sizes, default=0), max(sizes, default=0)
    width = (hi - lo) / BINS or 1
    filled = Counter(min(int((s - lo) / width), BINS - 1) for s in sizes)
    params = chunk_params(chunking, visual)
    return PreviewOut(
        strategy=chunking["strategy"],
        **params,
        tokenizer=chunking["tokenizer"] if tokens else None,
        chunk_count=len(chunks),
        skipped=len(chunks) - len(live),
        planned={
            "summarization_calls": sum(c.summarization_required for c in live),
            "embedding_inputs": len(live),
            "text_tokens": sum(
                len(encoding.encode(d.original_text))
                for d in drafts
                if d.status != "skipped"
            ),
        },
        distribution={
            "unit": "tokens" if tokens else "characters",
            "bins": [
                {
                    "start": lo + i * width,
                    "end": lo + (i + 1) * width,
                    "count": filled[i],
                }
                for i in range(BINS)
            ]
            if sizes
            else [],
        },
        modality_counts=dict(Counter(m for c in live for m in c.modalities)),
        visual_elements=report["visual_elements"],
        dropped=len(report["dropped_ids"]),
        source=source,
        chunks=chunks[body.offset : body.offset + body.limit],
        total=len(chunks),
        limit=body.limit,
        offset=body.offset,
    )
