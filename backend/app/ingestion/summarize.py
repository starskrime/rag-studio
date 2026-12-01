import asyncio
import base64
import time
from datetime import UTC, datetime

import openai
from langchain_core.exceptions import ModelRefusalError, OutputParserException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.ai import chat_model
from app.canonical import canonical_hash
from app.config import get_settings
from app.db import session_scope
from app.ingestion.pipeline import (
    STAGES,
    StageContext,
    StageError,
    StageResult,
    backoff_delay,
)
from app.logging import redact
from app.models import Artifact, Chunk, SearchRepresentationRow
from app.pipeline_config import estimate_cost
from app.prompts import PromptError, render
from app.storage import safe_path

# Bump whenever SearchRepresentation or the message layout changes; part of the cache key.
SCHEMA_VERSION = 1


class FormulaTranscription(BaseModel):
    source_id: str = Field(
        description="The bracketed id of the image the formula is read from; empty string when unknown."
    )
    latex: str = Field(description="LaTeX of the formula, exactly as readable.")
    confidence_note: str = Field(
        description="What is unclear or uncertain about this transcription; empty if nothing."
    )


class SearchRepresentation(BaseModel):
    search_text: str = Field(
        description="Search-optimized text describing the chunk. Use only what is visible or stated."
    )
    formula_transcriptions: list[FormulaTranscription] = Field(
        description="Formulas that can be read. Return an empty list rather than guess."
    )
    warnings: list[str] = Field(
        description="Unreadable, cut off or ambiguous parts, stated instead of invented."
    )


# First match wins: APITimeoutError is an APIConnectionError, so it must come first.
ERROR_CODES = (
    (openai.APITimeoutError, "timeout"),
    (openai.APIConnectionError, "connection"),
    (openai.RateLimitError, "rate_limited"),
    (openai.InternalServerError, "server_error"),
    (openai.AuthenticationError, "auth"),
    (openai.PermissionDeniedError, "auth"),
    (openai.BadRequestError, "bad_request"),
    (ModelRefusalError, "refusal"),
    (ValidationError, "invalid_output"),
    (OutputParserException, "invalid_output"),
)

# A 200 reply that the SDK refuses to parse. A retry reuses the run's snapshot, so the fix is a new run.
FINISH_REASON_ERRORS = {
    openai.LengthFinishReasonError: (
        "output_truncated",
        (
            "The model reached the output limit before finishing its reply (reasoning "
            "tokens count toward it). Raise Summarization > Output limit per call, "
            "then start a new run: a retry reuses this run's limit."
        ),
    ),
    openai.ContentFilterFinishReasonError: (
        "content_filter",
        (
            "The provider's content filter stopped the reply. "
            "Choose another summarization model, then start a new run."
        ),
    ),
}


class ChunkError(Exception):
    """A failure of one chunk that becomes a failed row, never a stage crash."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def skip_values(chunk, cfg: dict, diagnostic: str | None) -> dict | None:
    """Row values for a chunk that needs no model call, else None. Reads no prompt or model."""
    if chunk.status == "skipped":
        reason, text = "empty", None
    elif not chunk.summarization_required:
        reason, text = "text_only", chunk.original_text
        if cfg["prefix_section_title"] and chunk.section_title:
            text = f"{chunk.section_title}\n{text}"
    elif diagnostic == "raw_text_only":
        has_text = bool(chunk.original_text.strip())
        reason = "diagnostic_raw_text" if has_text else "diagnostic_no_text"
        text = chunk.original_text if has_text else None
    else:
        return None
    return {
        "status": "skipped",
        "skip_reason": reason,
        "representation_type": "original_text",
        "search_text": text,
    }


def build_job(chunk, artifacts_by_id: dict, snapshot: dict) -> dict:
    """Render the prompt and pick the images for one chunk; no I/O, no model call."""
    cfg = snapshot["config"]["effective"]["summarization"]
    model = snapshot["models"]["summarization"]
    params = model["applied_params"]
    prompt = snapshot["prompts"]["search_text"]
    refs = [
        r
        for r in chunk.asset_refs
        if cfg["include_table_image"] or r["kind"] != "table_image"
    ]
    if len(refs) > params["max_images_per_chunk"]:
        raise ChunkError(
            "too_many_assets",
            f"{len(refs)} images exceed summarization.max_images_per_chunk "
            f"({params['max_images_per_chunk']}); raise the limit and retry the run.",
        )
    assets = [artifacts_by_id[r["artifact_id"]] for r in refs]
    uncertain = chunk.classification["uncertain"]
    labels = [
        f"Image {n} [{a.sha256[:12]}]: {a.kind}, page {a.page_number}"
        + (
            ", flagged uncertain by the formula detector"
            if uncertain and a.kind == "formula_crop"
            else ""
        )
        for n, a in enumerate(assets, 1)
    ]
    try:
        rendered = render(
            {**prompt, "purpose": "search_text"},
            {
                "section_path": " > ".join(chunk.section_path),
                "original_text": chunk.original_text,
                "table_html": chunk.table_html or "",
                "asset_labels": "\n".join(labels),
            },
        )
    except PromptError as exc:
        raise StageError(exc.message) from exc
    images = [
        {
            "artifact_id": a.id,
            "sha256": a.sha256,
            "mime": a.mime,
            "width_px": a.width_px,
            "height_px": a.height_px,
            "detail": params["image_detail"],
        }
        for a in assets
    ]
    return {
        "chunk_id": chunk.id,
        **rendered,
        "files": [(a.relative_path, a.mime) for a in assets],
        "ai_input": {**rendered, "section_path": chunk.section_path, "images": images},
        "cache_key": canonical_hash(
            {
                "content_hash": chunk.content_hash,
                **rendered,
                "model": model["id"],
                "params": params,
                "prompt_version_id": prompt["version_id"],
                "prompt_hash": prompt["hash"],
                "schema_version": SCHEMA_VERSION,
                "images": sorted(a.sha256 for a in assets),
            }
        ),
    }


def is_transient(exc: Exception) -> bool:
    if isinstance(exc, openai.RateLimitError):
        return exc.code != "insufficient_quota"
    return isinstance(exc, (openai.APIConnectionError, openai.InternalServerError))


def failure_values(exc: Exception) -> dict:
    """{code, message} for a classified failure; anything else is a bug and is re-raised."""
    if type(exc) in FINISH_REASON_ERRORS:
        exc = ChunkError(*FINISH_REASON_ERRORS[type(exc)])
    if isinstance(exc, ChunkError):
        code = exc.code
    elif isinstance(exc, openai.RateLimitError) and not is_transient(exc):
        code = "quota"
    else:
        code = next((c for kind, c in ERROR_CODES if isinstance(exc, kind)), None)
    if code is None:
        raise exc
    return {"code": code, "message": redact(str(exc))[:300]}


async def summarize_one(job: dict, llm, cfg: dict, snapshot: dict) -> dict:
    """One model call with transient-only retries; returns the row values (never raises for a classified failure)."""
    model = snapshot["models"]["summarization"]["id"]
    prompt = snapshot["prompts"]["search_text"]
    settings = get_settings()
    values = {
        "representation_type": "ai_search_text",
        "model": model,
        "prompt_version_id": prompt["version_id"],
        "prompt_hash": prompt["hash"],
        "schema_version": SCHEMA_VERSION,
        "ai_input": job["ai_input"],
        "cache_key": job["cache_key"],
    }
    attempt = 0
    try:
        try:
            files = await asyncio.to_thread(
                lambda: [(m, safe_path(p).read_bytes()) for p, m in job["files"]]
            )
        except FileNotFoundError as exc:
            raise ChunkError(
                "asset_unavailable", "A stored image file is missing on disk."
            ) from exc
        images = [
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:{mime};base64,{base64.b64encode(data).decode()}",
                    "detail": meta["detail"],
                },
            }
            for (mime, data), meta in zip(files, job["ai_input"]["images"], strict=True)
        ]
        messages = [
            SystemMessage(job["system"]),
            HumanMessage([{"type": "text", "text": job["user"]}, *images]),
        ]
        while True:
            attempt += 1
            started = time.monotonic()
            try:
                result = await llm.ainvoke(messages)
                break
            except Exception as exc:
                if not is_transient(exc) or attempt > cfg["max_retries"]:
                    raise
                await asyncio.sleep(
                    backoff_delay(
                        attempt,
                        settings.pipeline_backoff_base_s,
                        settings.pipeline_backoff_cap_s,
                    )
                )
        duration_ms = round((time.monotonic() - started) * 1000)
        if result["parsing_error"]:
            raise result["parsing_error"]
        parsed, raw = result["parsed"], result["raw"]
        if not parsed.search_text.strip():
            raise ChunkError("empty_output", "The model returned empty search text.")
    except Exception as exc:  # noqa: BLE001 - failure_values re-raises anything unclassified
        return {
            **values,
            "status": "failed",
            "search_text": None,
            "error": failure_values(exc),
            "attempt": max(
                attempt, 1
            ),  # a failure before the first call is still attempt 1
        }
    usage = raw.usage_metadata
    cost = estimate_cost(
        snapshot["pricing"], model, usage["input_tokens"], usage["output_tokens"]
    )
    return {
        **values,
        "status": "completed",
        "search_text": parsed.search_text,
        "formula_transcriptions": [
            f.model_dump() for f in parsed.formula_transcriptions
        ],
        "warnings": parsed.warnings,
        "provider_model": raw.response_metadata.get("model_name"),
        "ai_output": {"parsed": parsed.model_dump()},
        "usage": {
            "input_tokens": usage["input_tokens"],
            "output_tokens": usage["output_tokens"],
            "total_tokens": usage["total_tokens"],
            "details": {
                "input_token_details": usage.get("input_token_details"),
                "output_token_details": usage.get("output_token_details"),
            },
        },
        "duration_ms": duration_ms,
        "cost": None if cost is None else float(cost),
        "currency": None if cost is None else snapshot["pricing"]["currency"],
        "error": None,
        "attempt": attempt,
    }


async def run_jobs(
    jobs: list[dict], llm, cfg: dict, snapshot: dict, check_cancelled, save
) -> None:
    """Run jobs under a concurrency bound; `save(job, values)` persists each chunk as it finishes."""
    gate = asyncio.Semaphore(cfg["concurrency"])

    async def one(job: dict) -> None:
        async with gate:
            await asyncio.to_thread(check_cancelled)
            values = await summarize_one(job, llm, cfg, snapshot)
        await save(job, values)

    results = await asyncio.gather(*(one(j) for j in jobs), return_exceptions=True)
    errors = [r for r in results if isinstance(r, BaseException)]
    if errors:  # in-flight chunks are saved first; a cancellation outranks other errors
        raise next((e for e in errors if isinstance(e, InterruptedError)), errors[0])


# Every column a row can carry, so one multi-row upsert serves skips, cache copies and calls.
# cache_key is "" for rows without a call: only completed model rows are looked up by key.
ROW_DEFAULTS = {
    "skip_reason": None,
    "search_text": None,
    "formula_transcriptions": [],
    "warnings": [],
    "model": None,
    "provider_model": None,
    "prompt_version_id": None,
    "prompt_hash": None,
    "schema_version": SCHEMA_VERSION,
    "ai_input": None,
    "ai_output": None,
    "usage": None,
    "duration_ms": None,
    "cost": None,
    "currency": None,
    "cache_key": "",
    "cache_hit": False,
    "cache_source_id": None,
    "error": None,
    "vector_id": None,
}
# What a cache hit copies from the row that made the call.
COPIED = (
    "representation_type",
    "search_text",
    "formula_transcriptions",
    "warnings",
    "model",
    "provider_model",
    "prompt_version_id",
    "prompt_hash",
    "schema_version",
    "ai_output",
    "cache_key",
)


def summary(run_id: str) -> dict:
    """Counts over every row of the run, so a retried run reports totals, not just its last attempt."""
    row = SearchRepresentationRow
    with session_scope() as s:
        groups = s.execute(
            select(
                row.status,
                row.skip_reason,
                row.cache_hit,
                func.count().label("n"),
                func.sum(func.json_extract(row.usage, "$.input_tokens")).label("tin"),
                func.sum(func.json_extract(row.usage, "$.output_tokens")).label("tout"),
                func.sum(row.cost).label("cost"),
                func.sum(row.duration_ms).label("ms"),
            )
            .where(row.run_id == run_id)
            .group_by(row.status, row.skip_reason, row.cache_hit)
        ).all()

    def count(match) -> int:
        return sum(g.n for g in groups if match(g))

    costs = [g.cost for g in groups if g.cost is not None]
    return {
        "total": count(lambda g: True),
        "skipped_text_only": count(lambda g: g.skip_reason == "text_only"),
        "skipped_empty": count(lambda g: g.skip_reason == "empty"),
        "skipped_diagnostic": count(
            lambda g: g.skip_reason in ("diagnostic_raw_text", "diagnostic_no_text")
        ),
        "ai_completed": count(lambda g: g.status == "completed" and not g.cache_hit),
        "cache_hits": count(lambda g: g.cache_hit),
        "failed": count(lambda g: g.status == "failed"),
        "input_tokens": sum(g.tin or 0 for g in groups),
        "output_tokens": sum(g.tout or 0 for g in groups),
        "cost": sum(costs) if costs else None,
        "duration_ms": sum(g.ms or 0 for g in groups),
    }


def persist(ctx: StageContext, rows: list[dict], attempts: dict[str, int]) -> None:
    """Upsert rows by chunk_id in one short transaction; `attempts` holds each chunk's earlier tries."""
    now = datetime.now(UTC)
    full = [
        {
            **ROW_DEFAULTS,
            **r,
            "run_id": ctx.run_id,
            "attempt": attempts.get(r["chunk_id"], 0) + r.get("attempt", 1),
            "created_at": now,
            "updated_at": now,
        }
        for r in rows
    ]
    stmt = sqlite_insert(SearchRepresentationRow).values(full)
    keep = {"chunk_id", "created_at"}
    ctx.write(
        lambda s: s.execute(
            stmt.on_conflict_do_update(
                index_elements=["chunk_id"],
                set_={k: stmt.excluded[k] for k in full[0] if k not in keep},
            )
        )
    )


def summarize_stage(ctx: StageContext) -> StageResult:
    """Skip, copy from cache or call the model for each chunk without a finished row; completed rows stay."""
    snapshot = ctx.snapshot
    cfg = snapshot["config"]["effective"]["summarization"]
    model = snapshot["models"]["summarization"]
    row = SearchRepresentationRow
    with session_scope() as s:
        chunks = list(
            s.scalars(
                select(Chunk).where(Chunk.run_id == ctx.run_id).order_by(Chunk.ordinal)
            )
        )
        artifacts = {
            a.id: a
            for a in s.scalars(
                select(Artifact).where(
                    Artifact.run_id == ctx.run_id,
                    Artifact.kind.in_(("image", "table_image", "formula_crop")),
                )
            )
        }
        prior = {
            r.chunk_id: r
            for r in s.execute(
                select(row.chunk_id, row.status, row.attempt).where(
                    row.run_id == ctx.run_id
                )
            )
        }
    attempts = {cid: r.attempt for cid, r in prior.items()}
    finished = {cid for cid, r in prior.items() if r.status != "failed"}
    rows, jobs = [], []
    for c in (c for c in chunks if c.id not in finished):
        if (skipped := skip_values(c, cfg, snapshot["diagnostic"])) is not None:
            rows.append({"chunk_id": c.id, **skipped})
            continue
        try:
            jobs.append(build_job(c, artifacts, snapshot))
        except ChunkError as exc:
            rows.append(
                {
                    "chunk_id": c.id,
                    "representation_type": "ai_search_text",
                    "status": "failed",
                    "error": failure_values(exc),
                }
            )
    with session_scope() as s:
        sources = {
            r.cache_key: r
            for r in s.scalars(
                select(row)
                .where(
                    row.status == "completed",
                    row.cache_key.in_([j["cache_key"] for j in jobs]),
                )
                .order_by(row.created_at)
            )
        }
    calls = []
    for job in jobs:
        if source := sources.get(job["cache_key"]):
            rows.append(
                {
                    "chunk_id": job["chunk_id"],
                    "status": "completed",
                    "cache_hit": True,
                    "cache_source_id": source.cache_source_id or source.id,
                    "ai_input": job["ai_input"],
                    **{k: getattr(source, k) for k in COPIED},
                }
            )
        else:
            calls.append(job)
    settings = get_settings()
    if (
        calls
        and not settings.rag_fake_ai
        and not settings.openai_api_key.get_secret_value()
    ):
        raise StageError(
            "OPENAI_API_KEY is not set, so multimodal chunks cannot be summarized. "
            "Set it in .env and retry the run."
        )

    def report() -> None:
        c = summary(ctx.run_id)
        ctx.emit(
            "chunk.progress",
            {
                "stage": "summarize",
                "done": c["total"],
                "total": len(chunks),
                "failed": c["failed"],
                "skipped": c["total"]
                - c["ai_completed"]
                - c["cache_hits"]
                - c["failed"],
            },
        )

    async def save(job: dict, values: dict) -> None:
        await asyncio.to_thread(
            persist, ctx, [{**values, "chunk_id": job["chunk_id"]}], attempts
        )
        await asyncio.to_thread(report)

    if rows:
        persist(ctx, rows, attempts)
        report()
    if calls:
        llm = chat_model(
            model["id"],
            timeout=cfg["timeout_s"],
            max_retries=0,
            max_completion_tokens=model["applied_params"]["max_output_tokens"],
            **(
                {}
                if model["applied_params"]["temperature"] is None
                else {"temperature": model["applied_params"]["temperature"]}
            ),
        ).with_structured_output(
            SearchRepresentation, method="json_schema", include_raw=True, strict=True
        )
        asyncio.run(run_jobs(calls, llm, cfg, snapshot, ctx.check_cancelled, save))
    counts = summary(ctx.run_id)
    if counts["failed"]:
        with session_scope() as s:
            first = s.scalar(
                select(func.json_extract(row.error, "$.code"))
                .where(row.run_id == ctx.run_id, row.status == "failed")
                .limit(1)
            )
        raise StageError(
            f"{counts['failed']} of {counts['total']} chunks failed (first error: {first}). "
            "Completed chunks are kept; retry the run to call only the failed ones."
        )
    return StageResult(counts=counts, artifact_refs=[])


STAGES.setdefault("summarize", summarize_stage)
