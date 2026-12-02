"""Ingestion matrix: plan prompt x config combinations by index_variant_key and launch only what is missing."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.chunk_preview import PreviewIn, chunk_preview
from app.config import get_settings
from app.errors import ApiError
from app.ingestion.pipeline import TERMINAL, launch_run
from app.models import (
    Document,
    DocumentVersion,
    IndexVariant,
    IndexVariantDocument,
    KnowledgeBase,
    PipelineRun,
    Prompt,
    PromptVersion,
    RunSnapshot,
)
from app.pipeline_config import estimate_cost, not_found
from app.snapshots import build_snapshot

COST_BASIS = (
    "summarization calls x (average chunk tokens in, max_output_tokens out) plus embedding "
    "tokens, at the configured prices; images and judge cost excluded"
)


class MatrixIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_version_ids: list[str] = Field(min_length=1)
    search_text_prompt_version_ids: list[str] = Field(min_length=1)
    config_version_ids: list[str] = Field(min_length=1)
    cost_ceiling_usd: float | None = Field(None, ge=0)
    max_llm_calls: int | None = Field(None, ge=1)
    dry_run: bool
    acknowledge_unknown_cost: bool = False


def reuse_decision(
    document_version_ids: list[str], ready: dict[str, set[str]], active: set[str]
) -> tuple[str, str | None, list[str]]:
    """(action, covering variant id, document versions still to launch) for one combination."""
    variant_id = max(ready, key=lambda v: len(ready[v]), default=None)
    covered = ready[variant_id] if variant_id else set()
    pending = [d for d in document_version_ids if d not in covered and d not in active]
    if pending:
        return "new", variant_id, pending
    if any(d not in covered for d in document_version_ids):
        return "reuse_in_progress", variant_id, pending
    return "reuse_ready", variant_id, pending


def plan_matrix(session: Session, kb_id: str, body: MatrixIn) -> dict:
    """Dry-run plan: keys, reuse actions, planned counts and estimate; writes nothing."""
    if session.get(KnowledgeBase, kb_id) is None:
        raise not_found("The knowledge base")
    dvs = list(dict.fromkeys(body.document_version_ids))
    prompts = list(dict.fromkeys(body.search_text_prompt_version_ids))
    configs = list(dict.fromkeys(body.config_version_ids))
    cap = get_settings().ingestion_matrix_max_runs
    if len(prompts) * len(configs) > cap:
        raise ApiError(
            "matrix_too_large",
            f"{len(prompts)} prompts x {len(configs)} configs exceeds the cap of {cap} combinations.",
            422,
            {"combinations": len(prompts) * len(configs), "max": cap},
        )
    found = session.scalars(
        select(DocumentVersion.id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(Document.knowledge_base_id == kb_id, DocumentVersion.id.in_(dvs))
    ).all()
    if len(found) != len(dvs):
        raise not_found("A document version of this knowledge base")
    purposes = dict(
        session.execute(
            select(PromptVersion.id, Prompt.purpose)
            .join(Prompt, Prompt.id == PromptVersion.prompt_id)
            .where(PromptVersion.id.in_(prompts))
        ).all()
    )
    if len(purposes) != len(prompts):
        raise not_found("A prompt version")
    if any(p != "search_text" for p in purposes.values()):
        raise ApiError(
            "prompt_purpose_mismatch",
            "Every prompt version must be a search_text prompt.",
            422,
        )

    ready: dict[str, dict[str, set[str]]] = {}
    for variant_id, key, dv in session.execute(
        select(
            IndexVariant.id,
            IndexVariant.index_variant_key,
            IndexVariantDocument.document_version_id,
        )
        .join(IndexVariantDocument, IndexVariantDocument.variant_id == IndexVariant.id)
        .where(
            IndexVariant.knowledge_base_id == kb_id,
            IndexVariant.status == "ready",
            IndexVariantDocument.removed_at.is_(None),
            IndexVariantDocument.document_version_id.in_(dvs),
        )
    ):
        ready.setdefault(key, {}).setdefault(variant_id, set()).add(dv)
    running: dict[str, dict[str, str]] = {}
    for run_id, dv, canonical in session.execute(
        select(PipelineRun.id, PipelineRun.document_version_id, RunSnapshot.canonical)
        .join(RunSnapshot, RunSnapshot.id == PipelineRun.snapshot_id)
        .where(
            PipelineRun.document_version_id.in_(dvs),
            PipelineRun.status.not_in(TERMINAL),
        )
    ):
        running.setdefault(canonical["index_variant_key"], {})[dv] = run_id

    previews: dict[tuple[str, str], dict | None] = {}
    combinations, reasons = [], set()
    for prompt in prompts:
        for config in configs:
            canonical, _ = build_snapshot(
                session,
                kind="ingestion",
                config_version_id=config,
                prompt_version_ids={"search_text": prompt},
                document_version_id=dvs[0],
            )
            key = canonical["index_variant_key"]
            action, variant_id, pending = reuse_decision(
                dvs, ready.get(key, {}), set(running.get(key, {}))
            )
            planned, cost = {"calls": 0, "inputs": 0, "tokens": 0}, Decimal(0)
            for dv in pending:
                if (config, dv) not in previews:
                    try:
                        previews[config, dv] = chunk_preview(
                            PreviewIn(
                                document_version_id=dv,
                                config_version_id=config,
                                limit=1,
                            )
                        ).planned
                    except ApiError as exc:
                        if exc.code != "partition_required":
                            raise
                        previews[config, dv] = None
                one = previews[config, dv]
                if one is None or planned is None:
                    planned = None
                    continue
                planned["calls"] += one["summarization_calls"]
                planned["inputs"] += one["embedding_inputs"]
                planned["tokens"] += one["text_tokens"]
            if planned is None:
                cost, reason = None, "partition_required"
            else:
                pricing, models = canonical["pricing"], canonical["models"]
                parts = (
                    [
                        estimate_cost(
                            pricing, models["embedding"]["id"], planned["tokens"]
                        )
                    ]
                    if pending
                    else []
                )
                if planned["calls"]:
                    average = planned["tokens"] // planned["inputs"]
                    parts.append(
                        estimate_cost(
                            pricing,
                            models["summarization"]["id"],
                            average * planned["calls"],
                            canonical["config"]["effective"]["summarization"][
                                "max_output_tokens"
                            ]
                            * planned["calls"],
                        )
                    )
                cost, reason = (
                    (None, "pricing_unavailable")
                    if None in parts
                    else (sum(parts, Decimal(0)), None)
                )
            reasons.add(reason)
            combinations.append(
                {
                    "search_text_prompt_version_id": prompt,
                    "config_version_id": config,
                    "index_variant_key": key,
                    "action": action,
                    "index_variant_id": variant_id,
                    "pending_document_version_ids": pending,
                    "run_ids": list(running.get(key, {}).values()),
                    "planned_runs": len(pending),
                    "planned_multimodal_calls": planned and planned["calls"],
                    "planned_embedding_inputs": planned and planned["inputs"],
                    "estimated_cost_usd": None if cost is None else float(cost),
                    "cost_unavailable_reason": reason,
                }
            )
    new = [c for c in combinations if c["planned_runs"]]
    calls = (
        None
        if any(c["planned_multimodal_calls"] is None for c in new)
        else sum(c["planned_multimodal_calls"] for c in new)
    )
    costs = [c["estimated_cost_usd"] for c in new]
    total = None if None in costs else sum(costs)
    reason = next(
        (r for r in ("partition_required", "pricing_unavailable") if r in reasons), None
    )
    exceeded = [
        name
        for name, value, limit in (
            ("cost", total, body.cost_ceiling_usd),
            ("calls", calls, body.max_llm_calls),
        )
        if value is not None and limit is not None and value > limit
    ]
    unknown = (total is None and body.cost_ceiling_usd is not None) or (
        calls is None and body.max_llm_calls is not None
    )
    return {
        "planned_runs": sum(c["planned_runs"] for c in combinations),
        "combinations_total": len(combinations),
        "max_combinations": cap,
        "reused": sum(c["action"] == "reuse_ready" for c in combinations),
        "in_progress": sum(c["action"] == "reuse_in_progress" for c in combinations),
        "planned_multimodal_calls": calls,
        "estimated_cost_usd": total,
        "cost_basis": COST_BASIS,
        "cost_unavailable_reason": reason if total is None and new else None,
        "exceeded": exceeded,
        "within_limits": not exceeded and not unknown,
        "combinations": combinations,
    }


def launch_matrix(kb_id: str, body: MatrixIn, plan: dict) -> dict:
    """Refuse an oversized, over-budget or unknown-cost plan, else launch each new pair once."""
    if plan["exceeded"]:
        raise ApiError(
            "budget_exceeded",
            f"The plan exceeds the given limit: {', '.join(plan['exceeded'])}.",
            422,
            {"exceeded": plan["exceeded"]},
        )
    if (
        plan["planned_runs"]
        and plan["estimated_cost_usd"] is None
        and not body.acknowledge_unknown_cost
    ):
        raise ApiError(
            "cost_unknown",
            "The cost cannot be estimated; send acknowledge_unknown_cost to launch anyway.",
            422,
            {"reason": plan["cost_unavailable_reason"]},
        )
    runs = []
    for c in plan["combinations"]:
        for dv in c["pending_document_version_ids"]:
            try:
                run, created = launch_run(
                    document_version_id=dv,
                    config_version_id=c["config_version_id"],
                    prompt_version_ids={
                        "search_text": c["search_text_prompt_version_id"]
                    },
                    idempotency_key=f"matrix:{kb_id}:{c['index_variant_key']}:{dv}",
                )
                run_id, action = run.id, "new" if created else "reuse_in_progress"
            except ApiError as exc:
                if exc.code != "run_in_progress":
                    raise
                run_id, action = exc.details["run_id"], "reuse_in_progress"
            runs.append(
                {
                    "run_id": run_id,
                    "index_variant_id": None,
                    "action": action,
                    "document_version_id": dv,
                    "index_variant_key": c["index_variant_key"],
                }
            )
        if not c["pending_document_version_ids"]:
            runs.append(
                {
                    "run_id": None,
                    "index_variant_id": c["index_variant_id"],
                    "action": c["action"],
                    "document_version_id": None,
                    "index_variant_key": c["index_variant_key"],
                }
            )
    return {"runs": runs}
