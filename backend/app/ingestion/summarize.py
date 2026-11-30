import asyncio
import base64
import re
import time

import openai
from langchain_core.exceptions import ModelRefusalError
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.canonical import canonical_hash
from app.config import get_settings
from app.ingestion.pipeline import StageError, backoff_delay
from app.pipeline_config import estimate_cost
from app.prompts import PromptError, render
from app.storage import safe_path

# Bump whenever SearchRepresentation or the message layout changes; part of the cache key.
SCHEMA_VERSION = 1


class FormulaTranscription(BaseModel):
    source_id: str = Field(
        description="Artifact id or element id of the formula; empty string when unknown."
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
    (ValueError, "invalid_output"),  # pydantic ValidationError and parser errors
)


class ChunkError(Exception):
    """A failure of one chunk that becomes a failed row, never a stage crash."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def redact(text: str) -> str:
    """OpenAI error text can echo an API key prefix; strip it and cap the length."""
    return re.sub(r"sk-[\w*-]+", "[redacted]", text)[:300]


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
        f"Image {n} [{a.id}]: {a.kind}, page {a.page_number}"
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
    if isinstance(exc, ChunkError):
        code = exc.code
    elif isinstance(exc, openai.RateLimitError) and not is_transient(exc):
        code = "quota"
    else:
        code = next((c for kind, c in ERROR_CODES if isinstance(exc, kind)), None)
    if code is None:
        raise exc
    return {"code": code, "message": redact(str(exc))}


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
            "attempt": attempt,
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
