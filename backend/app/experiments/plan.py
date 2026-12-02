"""Experiment plan: matrix expansion, validation, the frozen manifest and the idempotent create."""

import itertools
import math
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.canonical import canonical_hash
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.evaluation.datasets import Strict
from app.events import append_event
from app.models import (
    DatasetVersion,
    EvaluationCase,
    Experiment,
    ExperimentEvent,
    ExperimentVariant,
    IndexVariant,
    RunSnapshot,
)
from app.pipeline_config import estimate_cost, not_found
from app.prompts import PromptError, PromptNotFound, resolve_prompt_version
from app.snapshots import build_snapshot, create_snapshot

FIELDS = (
    "index_variant_id",
    "retrieval_config_version_id",
    "query_rewrite_prompt_version_id",
    "answer_prompt_version_id",
    "generation_config_version_id",
)
COST_BASIS = (
    "per planned result: context_token_budget tokens in and max_output_tokens out at the "
    "generation model's price, plus one rewrite call per follow-up when rewriting is on; "
    "images and the judge are excluded"
)


class Variant(Strict):
    label: str | None = None
    index_variant_id: str
    retrieval_config_version_id: str
    query_rewrite_prompt_version_id: str | None = None
    answer_prompt_version_id: str
    generation_config_version_id: str


class Explicit(Strict):
    mode: Literal["explicit"]
    variants: list[Variant]


class Generated(Strict):
    mode: Literal["one_factor", "cartesian"]
    base: Variant
    factors: dict[str, list[str | None]]

    @model_validator(mode="after")
    def known_factors(self) -> "Generated":
        if not set(self.factors) <= set(FIELDS) or not self.factors:
            raise ValueError(f"factors must be a non-empty subset of {list(FIELDS)}")
        if self.mode == "one_factor" and len(self.factors) != 1:
            raise ValueError("one_factor varies exactly one factor")
        return self


class Judge(Strict):
    prompt_version_id: str
    config_version_id: str


Matrix = Annotated[Explicit | Generated, Field(discriminator="mode")]


class ExperimentIn(Strict):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    dataset_version_id: str
    repetitions: int = Field(1, ge=1, le=5)
    case_concurrency: int = Field(2, ge=1)
    include_followups: bool = True
    cost_ceiling_usd: float | None = Field(None, ge=0)
    max_llm_calls: int = Field(ge=1)
    judge: Judge
    matrix: Matrix


def refuse(code: str, message: str, details: object | None = None) -> ApiError:
    return ApiError(code, message, 422, details)


def expand(matrix: Explicit | Generated) -> list[dict]:
    """The variants in a deterministic order: explicit as given, one_factor base then each value, cartesian by sorted factor name."""
    cap = get_settings().experiment_max_variants
    if matrix.mode == "explicit":
        rows = [(v.model_dump(exclude={"label"}), {}, v.label) for v in matrix.variants]
    else:
        base = matrix.base.model_dump(exclude={"label"})
        if matrix.mode == "one_factor":
            ((name, values),) = matrix.factors.items()
            combos = [{}, *({name: value} for value in values)]
        else:
            names = sorted(matrix.factors)
            size = math.prod(len(matrix.factors[n]) for n in names)
            if size > cap:  # before the product is built
                raise refuse(
                    "too_many_variants",
                    f"{size} variants exceed the cap of {cap}.",
                    {"variants": size, "max": cap},
                )
            combos = [
                dict(zip(names, values, strict=True))
                for values in itertools.product(*(matrix.factors[n] for n in names))
            ]
        rows = [({**base, **combo}, combo, None) for combo in combos]
    if not rows:
        raise refuse("empty_matrix", "The matrix expands to no variants.")
    if len(rows) > cap:
        raise refuse(
            "too_many_variants",
            f"{len(rows)} variants exceed the cap of {cap}.",
            {"variants": len(rows), "max": cap},
        )
    variants = [
        {"position": i, "label": label or f"v{i + 1}", "factors": factors, **fields}
        for i, (fields, factors, label) in enumerate(rows)
    ]
    for what, keys in (
        ("fields", [tuple(v[f] for f in FIELDS) for v in variants]),
        ("label", [v["label"] for v in variants]),
    ):
        if len(set(keys)) != len(keys):
            raise refuse(
                "duplicate_variant", f"Two variants have the same {what}.", {"by": what}
            )
    return variants


def freeze(session: Session, write: bool, **inputs) -> dict:
    """A snapshot as {id, canonical, hash}: created when writing, only built (id None) for a preview."""
    if write:
        snapshot = create_snapshot(session, **inputs)
        return {
            "id": snapshot.id,
            "canonical": snapshot.canonical,
            "hash": snapshot.hash,
        }
    canonical, digest = build_snapshot(session, **inputs)
    return {"id": None, "canonical": canonical, "hash": digest}


def validate_and_plan(session: Session, body: ExperimentIn, *, write: bool) -> dict:
    """Spec 5.2 in order, the first failure wins; with write=True the snapshots are created in the caller's transaction."""
    settings = get_settings()
    if body.case_concurrency > settings.experiment_max_concurrency:
        raise refuse(
            "validation_error",
            f"case_concurrency is capped at {settings.experiment_max_concurrency}.",
        )
    dataset = session.get(DatasetVersion, body.dataset_version_id)
    if dataset is None:
        raise not_found("The dataset version")
    all_cases = session.scalars(
        select(EvaluationCase)
        .where(EvaluationCase.version_id == dataset.id)
        .order_by(EvaluationCase.position)
    ).all()
    omitted = [
        c.case_id for c in all_cases if c.parent_case_id and not body.include_followups
    ]
    cases = [c for c in all_cases if c.case_id not in omitted]
    variants = expand(body.matrix)
    planned = len(variants) * body.repetitions * len(cases)
    if planned > settings.experiment_max_result_rows:
        raise refuse(
            "too_many_results",
            f"{planned} results exceed the cap of {settings.experiment_max_result_rows}.",
            {"planned_results": planned, "max": settings.experiment_max_result_rows},
        )

    indexes: dict[str, IndexVariant] = {}
    for v in variants:
        index = session.get(IndexVariant, v["index_variant_id"])
        if index is None:
            raise not_found("The index variant")
        indexes[index.id] = index
        if index.status != "ready":
            raise refuse(
                "variant_not_ready",
                f"Index variant {index.id} is {index.status}.",
                {"index_variant_id": index.id, "status": index.status},
            )
    hashes = {
        v["label"]: indexes[v["index_variant_id"]].source_manifest_hash
        for v in variants
    }
    if len(set(hashes.values())) > 1:
        raise refuse(
            "source_manifest_mismatch",
            "The index variants were built from different source documents.",
            hashes,
        )
    first = indexes[variants[0]["index_variant_id"]]
    checksums = {m["checksum"] for m in first.source_manifest}
    missing = {
        c.case_id: sorted(
            {a["document_sha256"] for a in c.evidence_anchors} - checksums
        )
        for c in cases
    }
    missing = {case_id: shas for case_id, shas in missing.items() if shas}
    if missing:
        raise refuse(
            "dataset_document_not_in_manifest",
            "Some cases cite documents the index variants do not hold.",
            missing,
        )

    pins = {(body.judge.prompt_version_id, "eval_judge")} | {
        (v[field], purpose)
        for v in variants
        for field, purpose in (
            ("query_rewrite_prompt_version_id", "query_rewrite"),
            ("answer_prompt_version_id", "answer"),
        )
        if v[field]
    }
    for version_id, purpose in sorted(pins):
        try:
            resolve_prompt_version(session, version_id, purpose=purpose)
        except PromptNotFound:
            raise not_found("A prompt version") from None
        except PromptError:
            raise refuse(
                "prompt_purpose_mismatch",
                f"Prompt version {version_id} is not a {purpose} prompt.",
                {"prompt_version_id": version_id, "expected": purpose},
            ) from None

    judge = freeze(
        session,
        write,
        kind="judge",
        config_version_id=body.judge.config_version_id,
        prompt_version_ids={"eval_judge": body.judge.prompt_version_id},
    )
    followups = sum(c.parent_case_id is not None for c in cases)
    parts: list[tuple[Decimal | None, int]] = []
    rewrites = 0
    for v in variants:
        v["retrieval"] = freeze(
            session,
            write,
            kind="retrieval",
            config_version_id=v["retrieval_config_version_id"],
            index_variant_id=v["index_variant_id"],
            prompt_version_ids=(
                {"query_rewrite": v["query_rewrite_prompt_version_id"]}
                if v["query_rewrite_prompt_version_id"]
                else None
            ),
        )
        v["generation"] = freeze(
            session,
            write,
            kind="generation",
            config_version_id=v["generation_config_version_id"],
            prompt_version_ids={"answer": v["answer_prompt_version_id"]},
        )
        retrieval, generation = (
            v["retrieval"]["canonical"],
            v["generation"]["canonical"],
        )
        group = retrieval["config"]["effective"]["retrieval"]
        calls = body.repetitions * followups if group["rewrite_enabled"] else 0
        rewrites += calls
        parts += [
            (
                estimate_cost(
                    generation["pricing"],
                    generation["models"]["generation"]["id"],
                    group["context_token_budget"],
                    generation["config"]["effective"]["generation"][
                        "max_output_tokens"
                    ],
                ),
                body.repetitions * len(cases),
            ),
            (
                estimate_cost(
                    retrieval["pricing"],
                    retrieval["models"]["rewrite"]["id"],
                    group["context_token_budget"],
                    group["rewrite_max_output_tokens"],
                ),
                calls,
            ),
        ]
    total = (
        None
        if any(unit is None and n for unit, n in parts)
        else sum((unit * n for unit, n in parts if n), Decimal(0))
    )
    if body.cost_ceiling_usd is not None and total is None:
        raise refuse(
            "pricing_unavailable",
            "A cost ceiling needs a price for every model the plan uses.",
        )
    return {
        "dataset": dataset,
        "cases": cases,
        "omitted_followups": omitted,
        "variants": variants,
        "indexes": indexes,
        "ingestion": {
            i.id: session.get(RunSnapshot, i.ingestion_snapshot_id)
            for i in indexes.values()
        },
        "judge": judge,
        "source_manifest_hash": first.source_manifest_hash,
        "planned_results": planned,
        "planned_llm_calls": planned + rewrites,
        "estimated_cost_usd": None if total is None else float(total),
    }


def build_manifest(plan: dict, body: ExperimentIn) -> dict:
    """Spec section 4: everything the worker and a reader need, from frozen rows only."""
    dataset, judge = plan["dataset"], plan["judge"]["canonical"]
    variants = []
    for v in plan["variants"]:
        index, retrieval, generation = (
            plan["indexes"][v["index_variant_id"]],
            v["retrieval"]["canonical"],
            v["generation"]["canonical"],
        )
        ingestion = plan["ingestion"][index.id]
        variants.append(
            {
                "position": v["position"],
                "label": v["label"],
                "factors": v["factors"],
                "index_variant": {
                    "id": index.id,
                    "kb_id": index.knowledge_base_id,
                    "index_variant_key": index.index_variant_key,
                    "collection_name": index.collection_name,
                    "embedding_model": index.embedding_model,
                    "embedding_dimensions": index.embedding_dimensions,
                    "source_manifest_hash": index.source_manifest_hash,
                    "ingestion_snapshot_id": ingestion.id,
                    "ingestion_snapshot_hash": ingestion.hash,
                },
                "retrieval": {
                    "snapshot_id": v["retrieval"]["id"],
                    "hash": v["retrieval"]["hash"],
                    "config_version_id": retrieval["config"]["version_id"],
                    "config_hash": retrieval["config"]["hash"],
                    "query_rewrite_prompt": {
                        k: retrieval["prompts"]["query_rewrite"][k]
                        for k in ("version_id", "hash", "revision")
                    },
                    "rewrite_model": retrieval["models"]["rewrite"]["id"],
                },
                "generation": {
                    "snapshot_id": v["generation"]["id"],
                    "hash": v["generation"]["hash"],
                    "config_version_id": generation["config"]["version_id"],
                    "config_hash": generation["config"]["hash"],
                    "answer_prompt": {
                        k: generation["prompts"]["answer"][k]
                        for k in ("version_id", "hash", "revision")
                    },
                    "model": generation["models"]["generation"]["id"],
                    "params": generation["models"]["generation"]["applied_params"],
                },
            }
        )
    snapshots = [judge] + [
        v[k]["canonical"] for v in plan["variants"] for k in ("retrieval", "generation")
    ]
    return {
        "schema_version": 1,
        "name": body.name,
        "created_by": "local",
        "request": body.model_dump(mode="json"),
        "dataset": {
            "dataset_id": dataset.dataset_id,
            "version_id": dataset.id,
            "revision": dataset.revision,
            "content_hash": dataset.content_hash,
            "case_count": len(plan["cases"]),
            "source_manifest": dataset.source_manifest,
            "rubric": dataset.rubric,
            "cases": [
                {
                    "case_id": c.case_id,
                    "position": c.position,
                    "parent_case_id": c.parent_case_id,
                }
                for c in plan["cases"]
            ],
            "omitted_followups": plan["omitted_followups"],
        },
        "source": {
            "source_manifest_hash": plan["source_manifest_hash"],
            "documents": sorted(
                (
                    {"document_sha256": m["checksum"], "filename": m["filename"]}
                    for m in next(iter(plan["indexes"].values())).source_manifest
                ),
                key=lambda d: d["document_sha256"],
            ),
        },
        "variants": variants,
        "judge": {
            "snapshot_id": plan["judge"]["id"],
            "hash": plan["judge"]["hash"],
            "config_version_id": judge["config"]["version_id"],
            "prompt": {
                k: judge["prompts"]["eval_judge"][k] for k in ("version_id", "hash")
            },
            "model": judge["models"]["judge"]["id"],
            "rubric": judge["config"]["effective"]["evaluation"]["rubric"],
            "include_images": judge["config"]["effective"]["evaluation"][
                "judge_include_images"
            ],
            "executed": False,
        },
        "models": {
            "embedding": sorted({i.embedding_model for i in plan["indexes"].values()}),
            "summarization": sorted(
                {
                    s.canonical["models"]["summarization"]["id"]
                    for s in plan["ingestion"].values()
                }
            ),
            "rewrite": sorted({v["retrieval"]["rewrite_model"] for v in variants}),
            "generation": sorted({v["generation"]["model"] for v in variants}),
            "judge": [judge["models"]["judge"]["id"]],
        },
        "pricing": {
            "currency": judge["pricing"]["currency"],
            "models": {
                k: p for s in snapshots for k, p in s["pricing"]["models"].items()
            },
        },
        "methodology": {
            "fresh_context_per_case": True,
            "followups": {
                "included": body.include_followups,
                "history": "parent question and answer of the same variant and repetition, bounded to generation.history_messages",
            },
            "repetitions": body.repetitions,
            "case_concurrency": body.case_concurrency,
            "case_timeout_s": get_settings().experiment_case_timeout_s,
            "max_llm_calls": body.max_llm_calls,
            "cost_ceiling": body.cost_ceiling_usd,
            "on_error": "a failed row is stored, never counted as correct, never skipped",
            "retry": "failed and cancelled rows only; a succeeded row is never rewritten",
            "metrics": "none computed in T17 (T18)",
            "cost": "message_cost over snapshot pricing, null when any component is unpriced",
        },
        "app": {
            "git_revision": judge["code"]["git_revision"],
            "schema_head": judge["schema_versions"]["db_migration_head"],
            "dependencies": judge["dependencies"],
        },
    }


def preview_experiment(body: ExperimentIn) -> dict:
    """Dry run: the same validation as create, nothing written."""
    with session_scope() as session:
        plan = validate_and_plan(session, body, write=False)
    return {
        "variants": [
            {k: v[k] for k in ("position", "label", "factors", *FIELDS)}
            for v in plan["variants"]
        ],
        "cases": len(plan["cases"]),
        "omitted_followups": plan["omitted_followups"],
        "planned_results": plan["planned_results"],
        "planned_llm_calls": plan["planned_llm_calls"],
        "judge_calls_planned": plan["planned_results"],
        "estimated_cost_usd": plan["estimated_cost_usd"],
        "cost_unavailable_reason": (
            "pricing_unavailable" if plan["estimated_cost_usd"] is None else None
        ),
        "cost_basis": COST_BASIS,
        "errors": [],
    }


def create_experiment(body: ExperimentIn, key: str | None) -> tuple[str, bool]:
    """Freeze snapshots and manifest in one write transaction; returns (id, created). A repeated key returns the first experiment."""

    def create(session: Session) -> tuple[str, bool]:
        # Before validating: a replay must not depend on variants that exist today.
        existing = key and session.scalar(
            select(Experiment).where(Experiment.idempotency_key == key)
        )
        if existing:
            if existing.manifest["request"] != body.model_dump(mode="json"):
                raise ApiError(
                    "idempotency_key_conflict",
                    "This Idempotency-Key was used with a different experiment.",
                    409,
                )
            return existing.id, False
        plan = validate_and_plan(session, body, write=True)
        manifest = build_manifest(plan, body)
        digest = canonical_hash(manifest)
        experiment = Experiment(
            name=body.name,
            dataset_version_id=plan["dataset"].id,
            manifest=manifest,
            manifest_hash=digest,
            source_manifest_hash=plan["source_manifest_hash"],
            status="draft",
            repetitions=body.repetitions,
            case_concurrency=body.case_concurrency,
            include_followups=body.include_followups,
            cost_ceiling_usd=(
                None
                if body.cost_ceiling_usd is None
                else str(Decimal(str(body.cost_ceiling_usd)))
            ),
            max_llm_calls=body.max_llm_calls,
            idempotency_key=key,
            created_at=datetime.now(UTC),
        )
        session.add(experiment)
        session.flush()
        for v in plan["variants"]:
            session.add(
                ExperimentVariant(
                    experiment_id=experiment.id,
                    label=v["label"],
                    position=v["position"],
                    index_variant_id=v["index_variant_id"],
                    retrieval_snapshot_id=v["retrieval"]["id"],
                    generation_snapshot_id=v["generation"]["id"],
                    judge_snapshot_id=plan["judge"]["id"],
                    factors=v["factors"],
                )
            )
        append_event(
            session,
            ExperimentEvent,
            "experiment_id",
            experiment.id,
            "experiment_status",
            {"status": "draft"},
        )
        return experiment.id, True

    return write_with_retry(create)
