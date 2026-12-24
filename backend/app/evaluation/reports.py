"""Evaluation reports: persisted per-result metrics, the aggregate leaderboard, the case grid and the drilldown."""

import csv
import json
from collections import defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from io import StringIO
from statistics import mean
from string import ascii_uppercase

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.api.elements import chunk_places
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.evaluation.metrics import (
    KS,
    LOW_N,
    METRICS_VERSION,
    aggregate_variant,
    result_metrics,
    total_cost,
)
from app.experiments.read import counts, get_experiment, planned_results
from app.models import (
    Chunk,
    Document,
    DocumentVersion,
    EvaluationCase,
    EvaluationJudgment,
    EvaluationResult,
    EvaluationResultMetrics,
    EvaluationReview,
    Experiment,
    ExperimentEvent,
    ExperimentVariant,
    IndexVariant,
    IndexVariantDocument,
    RunSnapshot,
    SearchRepresentationRow,
)
from app.pipeline_config import not_found

JUDGE_FIELDS = ("correctness", "faithfulness")
# the experiments-list headline: metric key -> the metric object (recall is read at the variant's K_primary, its largest K)
HEADLINE = {
    "recall_at_k": lambda m: m["recall_at_k"][max(m["recall_at_k"], key=int)],
    "mrr": lambda m: m["mrr"],
    "correctness": lambda m: m["judge"]["correctness"],
}


def blind_labels(experiment_id: str, variant_ids: list[str]) -> dict[str, str]:
    """`Variant A`, `B`, ... in the order of sha256(experiment|variant): stable, and unrelated to the plan order."""
    ordered = sorted(
        variant_ids, key=lambda v: sha256(f"{experiment_id}|{v}".encode()).hexdigest()
    )
    return {v: f"Variant {ascii_uppercase[i]}" for i, v in enumerate(ordered)}


def variants_of(session: Session, experiment: Experiment) -> list[ExperimentVariant]:
    return list(
        session.scalars(
            select(ExperimentVariant)
            .where(ExperimentVariant.experiment_id == experiment.id)
            .order_by(ExperimentVariant.position)
        )
    )


def variant_ks(session: Session, experiment: Experiment) -> dict[str, tuple[int, ...]]:
    """Reported K per variant: the standard ones not above its top_k, plus top_k itself (K_primary)."""
    out = {}
    for variant in variants_of(session, experiment):
        retrieval = session.get(RunSnapshot, variant.retrieval_snapshot_id).canonical
        top_k = retrieval["config"]["effective"]["retrieval"]["top_k"]
        out[variant.id] = tuple(sorted({k for k in KS if k <= top_k} | {top_k}))
    return out


def ensure_metrics(experiment_id: str) -> None:
    """Compute the metrics row of every succeeded result that has none of the current version (idempotent)."""
    with session_scope() as session:
        experiment = get_experiment(session, experiment_id)
        todo = session.scalars(
            select(EvaluationResult)
            .outerjoin(
                EvaluationResultMetrics,
                EvaluationResultMetrics.result_id == EvaluationResult.id,
            )
            .where(
                EvaluationResult.experiment_id == experiment_id,
                EvaluationResult.status == "succeeded",
                or_(
                    EvaluationResultMetrics.result_id.is_(None),
                    EvaluationResultMetrics.metrics_version != METRICS_VERSION,
                ),
            )
        ).all()
        if not todo:
            return
        ks = variant_ks(session, experiment)
        anchors = {
            c.case_id: c.evidence_anchors
            for c in session.scalars(
                select(EvaluationCase).where(
                    EvaluationCase.version_id == experiment.dataset_version_id
                )
            )
        }
        chunks = {
            chunk.id: {
                "document_sha256": checksum,
                "pages": chunk.pages,
                "bboxes": chunk.bboxes,
                "section_path": chunk.section_path,
                "modalities": chunk.modalities,
            }
            for chunk, checksum in session.execute(
                select(Chunk, Document.checksum)
                .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
                .join(Document, Document.id == DocumentVersion.document_id)
                .where(
                    Chunk.id.in_({c["chunk_id"] for r in todo for c in r.candidates})
                )
            )
        }
        now = datetime.now(UTC)
        values = [
            {
                "result_id": r.id,
                "metrics_version": METRICS_VERSION,
                "computed_at": now,
                **result_metrics(
                    {
                        "citations": r.citations,
                        "selected_sources": r.selected_sources,
                        "candidates": r.candidates,
                    },
                    {"anchors": anchors[r.case_id]},
                    chunks,
                    get_settings().evidence_min_bbox_overlap,
                    ks[r.experiment_variant_id],
                ),
            }
            for r in todo
        ]
    insert_ = insert(EvaluationResultMetrics)
    # A concurrent call that computed the same version first wins; only an older version is replaced.
    stmt = insert_.on_conflict_do_update(
        index_elements=["result_id"],
        set_={k: insert_.excluded[k] for k in values[0] if k != "result_id"},
        where=EvaluationResultMetrics.metrics_version != METRICS_VERSION,
    )
    write_with_retry(
        lambda s: s.execute(stmt, values)
    )  # executemany: one row per parameter set stays under SQLite's variable limit


def filtered_cases(
    session: Session, experiment: Experiment, filters: dict
) -> list[EvaluationCase]:
    """The experiment's cases (follow-ups it left out are excluded) that pass the filters, in dataset order."""
    query = select(EvaluationCase).where(
        EvaluationCase.version_id == experiment.dataset_version_id,
        EvaluationCase.case_id.in_(
            [c["case_id"] for c in experiment.manifest["dataset"]["cases"]]
        ),
    )
    for key, column in (
        ("modality", EvaluationCase.modality),
        ("category", EvaluationCase.category),
        ("answerable", EvaluationCase.answerable),
        ("question_id", EvaluationCase.case_id),
    ):
        if key in filters:
            query = query.where(column == filters[key])
    return list(session.scalars(query.order_by(EvaluationCase.position)))


def reviews_of(
    session: Session, judgment_ids: list[str]
) -> dict[str, list[EvaluationReview]]:
    """Reviews per judgment, oldest first."""
    out: dict[str, list[EvaluationReview]] = {}
    for review in session.scalars(
        select(EvaluationReview)
        .where(EvaluationReview.judgment_id.in_(judgment_ids))
        .order_by(EvaluationReview.created_at, EvaluationReview.id)
    ):
        out.setdefault(review.judgment_id, []).append(review)
    return out


def effective_scores(
    judgment: EvaluationJudgment, reviews: list[EvaluationReview]
) -> dict | None:
    """Scores of a succeeded judgment; per field the latest human review with a value wins (spec 5.7)."""
    if judgment.status != "succeeded":
        return None
    parsed = judgment.output["parsed"]
    scores = {"abstained": parsed["abstained"], "cost_usd": judgment.cost_usd}
    for field in JUDGE_FIELDS:
        human = next(
            (
                getattr(r, field)
                for r in reversed(reviews)
                if getattr(r, field) is not None
            ),
            None,
        )
        scores[field] = (
            {"score": parsed[field], "source": "judge"}
            if human is None
            else {"score": human, "source": "human"}
        )
    return scores


def columns_of(row) -> dict:
    return {c.key: getattr(row, c.key) for c in row.__table__.columns}


def result_rows(
    session: Session, experiment: Experiment, case_ids: list[str]
) -> list[dict]:
    """The rows `aggregate_variant` takes, one per result of the given cases."""
    found = session.execute(
        select(EvaluationResult, EvaluationResultMetrics, EvaluationJudgment)
        .outerjoin(
            EvaluationResultMetrics,
            EvaluationResultMetrics.result_id == EvaluationResult.id,
        )
        .outerjoin(
            EvaluationJudgment, EvaluationJudgment.result_id == EvaluationResult.id
        )
        .where(
            EvaluationResult.experiment_id == experiment.id,
            EvaluationResult.case_id.in_(case_ids),
        )
    ).all()
    reviews = reviews_of(session, [j.id for _, _, j in found if j])
    answerable = {
        c.case_id: c.answerable
        for c in session.scalars(
            select(EvaluationCase).where(
                EvaluationCase.version_id == experiment.dataset_version_id,
                EvaluationCase.case_id.in_(case_ids),
            )
        )
    }
    return [
        {
            "variant_id": r.experiment_variant_id,
            "case_id": r.case_id,
            "repetition": r.repetition,
            "status": r.status,
            "answerable": answerable[r.case_id],
            "total_ms": r.total_ms,
            "usage": r.usage,
            "cost_usd": r.cost_usd,
            "metrics": columns_of(m) if m else None,
            "judge": effective_scores(j, reviews.get(j.id, [])) if j else None,
        }
        for r, m, j in found
    ]


def ingestion_cost(session: Session, index: IndexVariant) -> dict:
    """Estimated cost of building the index: its embedding cost plus the uncached summaries of its member runs.

    Its own metric, never added to query cost."""
    summaries = session.scalars(
        select(SearchRepresentationRow.cost).where(
            SearchRepresentationRow.run_id.in_(
                select(IndexVariantDocument.run_id).where(
                    IndexVariantDocument.variant_id == index.id,
                    IndexVariantDocument.removed_at.is_(None),
                )
            ),
            SearchRepresentationRow.representation_type == "ai_search_text",
            SearchRepresentationRow.status == "completed",
            SearchRepresentationRow.cache_hit.is_(False),
        )
    ).all()
    costs = [
        (index.usage or {}).get("cost"),
        *(None if c is None else str(c) for c in summaries),
    ]
    return total_cost(costs, "deterministic") | {"estimated": True}


def judge_block(session: Session, experiment: Experiment) -> dict:
    """Which judge ran (snapshot, model, prompt version) and how far it got; `active` is true while a run is going; `stopped_reason` is the last finished run's stop."""
    judge = experiment.manifest["judge"]
    judged = dict(
        session.execute(
            select(EvaluationJudgment.status, func.count())
            .join(EvaluationResult, EvaluationResult.id == EvaluationJudgment.result_id)
            .where(EvaluationResult.experiment_id == experiment.id)
            .group_by(EvaluationJudgment.status)
        ).all()
    )
    last = session.execute(
        select(ExperimentEvent.event_type, ExperimentEvent.payload)
        .where(
            ExperimentEvent.experiment_id == experiment.id,
            ExperimentEvent.event_type.in_(
                ("judge_started", "judge_progress", "judge_finished")
            ),
        )
        .order_by(ExperimentEvent.sequence.desc())
        .limit(1)
    ).first()
    finished = last is not None and last.event_type == "judge_finished"
    return {
        "snapshot_id": judge["snapshot_id"],
        "hash": judge["hash"],
        "model": judge["model"],
        "prompt": judge["prompt"],
        "planned": session.scalar(
            select(func.count()).where(
                EvaluationResult.experiment_id == experiment.id,
                EvaluationResult.status == "succeeded",
            )
        ),
        **{s: judged.get(s, 0) for s in ("pending", "running", "succeeded", "failed")},
        # active from the start event until the finish event: a budget stop or a failed task leaves pending rows that are not being judged
        "active": last is not None
        and not finished
        and bool(judged.get("pending", 0) + judged.get("running", 0)),
        "stopped_reason": last.payload["stopped_reason"] if finished else None,
    }


def aggregate(
    session: Session,
    experiment: Experiment,
    filters: dict,
) -> dict:
    """The leaderboard (spec 4): one entry per variant with every metric over the filtered cases."""
    cases = filtered_cases(session, experiment, filters)
    rows = result_rows(session, experiment, [c.case_id for c in cases])
    all_variants = variants_of(session, experiment)
    labels = blind_labels(experiment.id, [v.id for v in all_variants])
    ks = variant_ks(session, experiment)
    planned = {m["position"]: m for m in experiment.manifest["variants"]}
    judge = experiment.manifest["judge"]
    variants = []
    for v in all_variants:
        if filters.get("variant_id", v.id) != v.id:
            continue
        mine = [r for r in rows if r["variant_id"] == v.id]
        metrics = aggregate_variant(mine, ks[v.id])
        counts = metrics.pop("counts")
        counts["planned"] = len(cases) * experiment.repetitions
        counts["not_run"] = counts["planned"] - counts["succeeded"] - counts["failed"]
        index = session.get(IndexVariant, v.index_variant_id)
        metrics["cost"]["ingestion"] = ingestion_cost(session, index)
        for key in ("faithfulness", "faithfulness_full"):
            metrics["judge"][key]["limitation"] = (
                "Judge sees evidence text and table HTML only; "
                + (
                    "judge_include_images is on but images are not sent in this version"
                    if judge.get("include_images")
                    else "images are not sent"
                )
            )
        manifest = planned[v.position]
        variants.append(
            {
                "variant_id": v.id,
                "label": v.label,
                "blind_label": labels[v.id],
                "position": v.position,
                "diagnostic": index.diagnostic,
                "factors": v.factors,
                "k_primary": max(ks[v.id]),
                "config_hashes": {
                    "ingestion": manifest["index_variant"]["ingestion_snapshot_hash"],
                    "retrieval": manifest["retrieval"]["hash"],
                    "generation": manifest["generation"]["hash"],
                    "judge": judge["hash"],
                },
                "counts": counts,
                "repetitions": {
                    "planned": experiment.repetitions,
                    "succeeded": len(
                        {r["repetition"] for r in mine if r["status"] == "succeeded"}
                    ),
                },
                "metrics": metrics,
            }
        )
    return {
        "experiment_id": experiment.id,
        "dataset_version_id": experiment.dataset_version_id,
        "dataset_hash": experiment.manifest["dataset"]["content_hash"],
        "filters": filters,
        # the fake switch only exists under APP_ENV=test, where config ids are real-looking but nothing is measured
        "fake_provider": get_settings().rag_fake_ai
        or any(
            str(m).startswith("fake")
            for ms in experiment.manifest["models"].values()
            for m in ms
        ),
        "methodology": {
            "metrics_version": METRICS_VERSION,
            "evidence_min_bbox_overlap": get_settings().evidence_min_bbox_overlap,
            "low_n": LOW_N,
            "ks": list(KS),
        },
        "judge": judge_block(session, experiment),
        "variants": variants,
    }


def cases_grid(
    session: Session, experiment: Experiment, filters: dict, page: int, page_size: int
) -> dict:
    """One row per case with a cell per variant: the mean over its succeeded repetitions, null when unavailable."""
    cases = filtered_cases(session, experiment, filters)
    shown = cases[(page - 1) * page_size : page * page_size]
    rows = result_rows(session, experiment, [c.case_id for c in shown])
    ks = variant_ks(session, experiment)
    variants = [
        v
        for v in variants_of(session, experiment)
        if filters.get("variant_id", v.id) == v.id
    ]

    def avg(values: list) -> float | None:
        return mean(values) if values else None

    def cell(v: ExperimentVariant, case: EvaluationCase) -> dict:
        mine = [
            r for r in rows if r["variant_id"] == v.id and r["case_id"] == case.case_id
        ]
        done = [r for r in mine if r["status"] == "succeeded"]
        known = [
            r["metrics"]
            for r in done
            if not r["metrics"]["unavailable_reason"] and r["metrics"]["anchors_total"]
        ]
        k = str(max(ks[v.id]))
        return {
            "variant_id": v.id,
            "repetitions_succeeded": len(done),
            "recall_at_k": avg(
                [m["covered_at"][k] / m["anchors_total"] for m in known]
            ),
            "reciprocal_rank": avg([m["reciprocal_rank"] for m in known]),
            **{
                field: avg([r["judge"][field]["score"] / 2 for r in done if r["judge"]])
                for field in JUDGE_FIELDS
            },
            "abstained": all(r["metrics"]["abstained"] for r in done) if done else None,
            "failed": sum(r["status"] == "failed" for r in mine),
        }

    return {
        "items": [
            {
                "case_id": c.case_id,
                "position": c.position,
                "question": c.question,
                "modality": c.modality,
                "category": c.category,
                "answerable": c.answerable,
                "cells": [cell(v, c) for v in variants],
            }
            for c in shown
        ],
        "total": len(cases),
        "page": page,
        "page_size": page_size,
    }


def case_drilldown(session: Session, experiment: Experiment, case_id: str) -> dict:
    """One case across variants and repetitions: answers, flagged candidates, citations, judgments and ids."""
    found = filtered_cases(session, experiment, {"question_id": case_id})
    if not found:
        raise not_found("The case")
    (case,) = found
    results = session.execute(
        select(EvaluationResult, EvaluationResultMetrics)
        .outerjoin(
            EvaluationResultMetrics,
            EvaluationResultMetrics.result_id == EvaluationResult.id,
        )
        .where(
            EvaluationResult.experiment_id == experiment.id,
            EvaluationResult.case_id == case_id,
        )
        .order_by(EvaluationResult.repetition)
    ).all()
    judgments: dict[str, list[EvaluationJudgment]] = {}
    for j in session.scalars(
        select(EvaluationJudgment)
        .where(EvaluationJudgment.result_id.in_([r.id for r, _ in results]))
        .order_by(EvaluationJudgment.created_at, EvaluationJudgment.id)
    ):
        judgments.setdefault(j.result_id, []).append(j)
    reviews = reviews_of(session, [j.id for js in judgments.values() for j in js])
    cited = {
        s["chunk_id"]
        for r, _ in results
        for s in r.selected_sources or []
        if s["source_id"] in r.citations["valid"]
    }
    documents = dict(
        session.execute(
            select(Chunk.id, DocumentVersion.document_id)
            .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
            .where(Chunk.id.in_(cited))
        ).all()
    )
    places = {}
    rows_by_run: dict[str, list] = defaultdict(list)
    for row in session.execute(
        select(Chunk.id, Chunk.run_id, Chunk.source_elements).where(Chunk.id.in_(cited))
    ):
        rows_by_run[row.run_id].append(row)
    for rows in rows_by_run.values():
        try:  # the elements file of an old run can be gone: only that run's citations have no region
            places |= chunk_places(session, rows)
        except (ApiError, FileNotFoundError):
            continue

    def repetition(r: EvaluationResult, m: EvaluationResultMetrics | None) -> dict:
        stored = columns_of(m) if m else None
        known = stored and not stored["unavailable_reason"]
        covers = (
            {h["rank"]: h["covers"] for h in stored["candidate_hits"]} if known else {}
        )
        basis = (
            {a["rank"]: a["match_basis"] for a in stored["anchor_hits"]}
            if known
            else {}
        )
        sources = {s["source_id"]: s for s in r.selected_sources or []}
        citations = (
            (
                [
                    {
                        "source_id": sid,
                        "valid": True,
                        "chunk_id": sources[sid]["chunk_id"],
                        "document_id": documents.get(sources[sid]["chunk_id"]),
                        "filename": sources[sid]["filename"],
                        "pages": sources[sid]["pages"],
                        "marker_spans": spans,
                        "bbox_frac": places.get(sources[sid]["chunk_id"], (None, []))[1]
                        or None,
                    }
                    for sid, spans in r.citations["valid"].items()
                ]
                + [{"valid": False, **w} for w in r.citations["invalid"]]
            )
            if r.citations
            else []
        )
        return {
            "repetition": r.repetition,
            "status": r.status,
            "attempt": r.attempt,
            "error": {"code": r.error_code, "message": r.error_message}
            if r.error_code
            else None,
            "answer": r.answer,
            "rewritten_query": r.rewritten_query,
            "candidates": [
                c
                | {
                    "hit": bool(covers.get(c["rank"])) if known else None,
                    "match_basis": basis.get(c["rank"]),
                }
                for c in r.candidates or []
            ],
            "selected_sources": r.selected_sources,
            "citations": citations,
            "judgments": [
                {
                    **{
                        k: getattr(j, k)
                        for k in (
                            "id",
                            "status",
                            "prompt_version_id",
                            "requested_model",
                            "returned_model",
                            "output",
                            "usage",
                            "cost_usd",
                            "error_code",
                            "error_message",
                        )
                    },
                    "scores": effective_scores(j, reviews.get(j.id, [])),
                    "reviews": [columns_of(v) for v in reviews.get(j.id, [])],
                }
                for j in judgments.get(r.id, [])
            ],
            "metrics": stored,
            "prompt_hashes": (r.trace_ref or {}).get("prompt_hashes"),
            "usage": r.usage,
            "cost_usd": r.cost_usd,
            "total_ms": r.total_ms,
        }

    variants = variants_of(session, experiment)
    labels = blind_labels(experiment.id, [v.id for v in variants])
    return {
        "experiment_id": experiment.id,
        "case": columns_of(case),
        "variants": [
            {
                "variant_id": v.id,
                "label": v.label,
                "blind_label": labels[v.id],
                "snapshot_ids": {
                    "ingestion": session.get(
                        IndexVariant, v.index_variant_id
                    ).ingestion_snapshot_id,
                    "retrieval": v.retrieval_snapshot_id,
                    "generation": v.generation_snapshot_id,
                    "judge": v.judge_snapshot_id,
                },
                "repetitions": [
                    repetition(r, m)
                    for r, m in results
                    if r.experiment_variant_id == v.id
                ],
            }
            for v in variants
        ],
    }


LIMITATIONS = (
    "A judge is a model: its scores are subjective, not reproducible across models or runs, and it may share biases with the answer model. Judge metrics are never merged with deterministic ones.",
    "Structural abstention counts a model's refusal only when it uses the refusal token; one that declines in its own words is seen by the judge alone.",
    "A purged chunk removes its row from recall; judging that row fails with evidence_unavailable.",
    "Judge images are not sent: faithfulness of image-only evidence is not assessed.",
    "Ingestion cost is an estimate (embedding tokens are tiktoken estimates); carry-forward members are attributed to the variant that holds them.",
    "Percentiles averaged across repetitions summarise a small sample; low_n is flagged.",
    "Variant labels are copied verbatim from the experiment.",
)
FORMATS = {
    "csv": ("text/csv", "csv"),
    "json": ("application/json", "json"),
    "markdown": ("text/markdown", "md"),
}


def safe_cell(value):
    """Spreadsheet formula guard: a string that starts like a formula gets a leading apostrophe."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return "" if value is None else value


def md_cell(value) -> str:
    """A Markdown table cell: a pipe in a label or name must not start a new column."""
    return str(value).replace("|", "\\|")


def flat_metrics(node: dict, prefix: str = "") -> dict[str, dict]:
    """Every metric object of a variant's metrics tree under its dotted path."""
    if "unavailable_reason" in node:
        return {prefix: node}
    return {
        path: m
        for key, child in node.items()
        if isinstance(child, dict)
        for path, m in flat_metrics(child, f"{prefix}.{key}" if prefix else key).items()
    }


def metric_text(m: dict) -> str:
    return (
        f"unavailable ({m['unavailable_reason']})"
        if m["value"] is None
        else str(m["value"])
    )


def export(
    session: Session, experiment: Experiment, fmt: str, level: str
) -> tuple[bytes, str, str]:
    """The experiment as csv, json or markdown with its hashes, denominators, judge settings and limitations.

    Markdown carries the aggregate only; `level=cases` adds the per-result rows to csv and json.
    """
    data = aggregate(session, experiment, {})
    manifest = experiment.manifest
    planned = {m["position"]: m for m in manifest["variants"]}
    judge = data["judge"] | {
        "rubric": manifest["judge"]["rubric"],
        "executed": data["judge"]["succeeded"] + data["judge"]["failed"] > 0,
    }
    fake = data["fake_provider"]
    head = {
        "experiment_id": experiment.id,
        "name": experiment.name,
        "status": experiment.status,
        "manifest_hash": experiment.manifest_hash,
        "dataset_version_id": experiment.dataset_version_id,
        "dataset_hash": data["dataset_hash"],
        "source_manifest_hash": experiment.source_manifest_hash,
        "git_revision": manifest["app"]["git_revision"],
        "schema_head": manifest["app"]["schema_head"],
        "dependencies": manifest["app"]["dependencies"],
        "repetitions": experiment.repetitions,
    }
    variants = [
        v
        | {
            "prompts": {
                "query_rewrite": planned[v["position"]]["retrieval"][
                    "query_rewrite_prompt"
                ],
                "answer": planned[v["position"]]["generation"]["answer_prompt"],
            }
        }
        for v in data["variants"]
    ]
    cases = []
    if level == "cases":
        rows = result_rows(
            session, experiment, [c["case_id"] for c in manifest["dataset"]["cases"]]
        )
        questions = {
            c.case_id: c.question for c in filtered_cases(session, experiment, {})
        }
        stored = {
            (r.experiment_variant_id, r.case_id, r.repetition): r
            for r in session.scalars(
                select(EvaluationResult).where(
                    EvaluationResult.experiment_id == experiment.id
                )
            )
        }
        labels = {v["variant_id"]: v["label"] for v in variants}
        for r in sorted(
            rows, key=lambda r: (r["variant_id"], r["case_id"], r["repetition"])
        ):
            kept = stored[r["variant_id"], r["case_id"], r["repetition"]]
            m, j = r["metrics"], r["judge"]
            cases.append(
                {
                    "variant": labels[r["variant_id"]],
                    "case_id": r["case_id"],
                    "question": questions.get(r["case_id"]),
                    "repetition": r["repetition"],
                    "status": r["status"],
                    "answerable": r["answerable"],
                    "answer": kept.answer,
                    "error_code": kept.error_code,
                    "total_ms": r["total_ms"],
                    "cost_usd": r["cost_usd"],
                    "reciprocal_rank": m and m["reciprocal_rank"],
                    "abstained": m and m["abstained"],
                    "metrics_unavailable_reason": m and m["unavailable_reason"],
                    "correctness": j and j["correctness"] and j["correctness"]["score"],
                    "faithfulness": j
                    and j["faithfulness"]
                    and j["faithfulness"]["score"],
                }
            )
    name = f"experiment-{experiment.id}-{level}"
    media_type, ext = FORMATS[fmt]
    if fmt == "json":
        doc = {
            "fake_provider": fake,
            "manifest": head,
            "methodology": data["methodology"],
            "variants": variants,
            "judge": judge,
            "limitations": list(LIMITATIONS),
        }
        if level == "cases":
            doc["cases"] = cases
        body = json.dumps(doc, indent=2, default=str)
    elif fmt == "csv":
        out = StringIO()
        writer = csv.writer(out)
        if level == "cases":
            columns = list(cases[0]) if cases else []
            writer.writerow(["fake_provider", *columns])
            writer.writerows([fake, *(safe_cell(c[k]) for k in columns)] for c in cases)
        else:
            flats = [flat_metrics(v["metrics"]) for v in variants]
            paths = list(dict.fromkeys(p for f in flats for p in f))
            writer.writerow(
                [
                    "fake_provider", "variant", "variant_id", "dataset_hash", "git_revision",
                    "ingestion_hash", "retrieval_hash", "generation_hash", "judge_hash",
                    *(f"{p}{suffix}" for p in paths for suffix in ("", "_n", "_denominator", "_kind", "_unavailable_reason")),
                ]
            )  # fmt: skip
            for v, flat in zip(variants, flats, strict=True):
                hashes = v["config_hashes"]
                writer.writerow(
                    [
                        fake, safe_cell(v["label"]), v["variant_id"], head["dataset_hash"],
                        head["git_revision"], hashes["ingestion"], hashes["retrieval"],
                        hashes["generation"], hashes["judge"],
                        *(
                            safe_cell(x)
                            for p in paths
                            for m in [flat.get(p) or {}]
                            for x in (m.get("value"), m.get("n"), m.get("denominator"), m.get("kind"), m.get("unavailable_reason"))
                        ),
                    ]
                )  # fmt: skip
        body = out.getvalue()
    else:
        lines = [f"# Experiment {experiment.name}", ""]
        if fake:
            lines += [
                "> Fake provider: model ids start with `fake`; these numbers are not measurements of a real model.",
                "",
            ]
        lines += ["## Manifest", "", "| Field | Value |", "|---|---|"]
        lines += [
            f"| {k} | {md_cell(v)} |" for k, v in head.items() if k != "dependencies"
        ]
        lines += [
            f"| dependency {k} | {md_cell(v)} |"
            for k, v in head["dependencies"].items()
        ]
        lines += [
            "",
            "## Variants",
            "",
            "| Variant | Ingestion | Retrieval | Generation | Judge |",
            "|---|---|---|---|---|",
        ]
        lines += [
            f"| {md_cell(v['label'])} | "
            + " | ".join(
                v["config_hashes"][k]
                for k in ("ingestion", "retrieval", "generation", "judge")
            )
            + " |"
            for v in variants
        ]
        for v in variants:
            lines += [
                "",
                f"## Aggregate: {v['label']}",
                "",
                "| Metric | Value | n | Denominator | Kind |",
                "|---|---|---|---|---|",
            ]
            lines += [
                f"| {p} | {metric_text(m)} | {m['n']} | {m['denominator']} | {m['kind']} |"
                for p, m in flat_metrics(v["metrics"]).items()
            ]
        lines += [
            "",
            "## Judge",
            "",
            f"- Model: {judge['model']}",
            f"- Prompt version: {judge['prompt']['version_id']} ({judge['prompt']['hash']})",
            f"- Snapshot hash: {judge['hash']}",
            f"- Rubric: {json.dumps(judge['rubric'])}",
            f"- Executed: {judge['executed']}",
        ]
        lines += ["", "## Limitations", "", *(f"- {t}" for t in LIMITATIONS), ""]
        body = "\n".join(lines)
    return body.encode(), media_type, f"{name}.{ext}"


def overview(session: Session) -> list[dict]:
    """The latest three experiments with real counts; a headline only when the experiment has one variant."""
    out = []
    for e in session.scalars(
        select(Experiment).order_by(Experiment.created_at.desc()).limit(3)
    ):
        done = counts(session, e.id)
        planned = planned_results(e)
        headline = {"recall_at_k": None, "mrr": None, "correctness": None}
        reason = "multiple_variants"
        if len(e.manifest["variants"]) == 1:
            ensure_metrics(e.id)
            (v,) = aggregate(session, e, {})["variants"]
            headline = {k: HEADLINE[k](v["metrics"])["value"] for k in headline}
            reason = None
        out.append(
            {
                "id": e.id,
                "name": e.name,
                "status": e.status,
                "planned": planned,
                "succeeded": done["succeeded"],
                "failed": done["failed"],
                "not_run": planned - done["succeeded"] - done["failed"],
                "judged": session.scalar(
                    select(func.count())
                    .select_from(EvaluationJudgment)
                    .join(
                        EvaluationResult,
                        EvaluationResult.id == EvaluationJudgment.result_id,
                    )
                    .where(
                        EvaluationResult.experiment_id == e.id,
                        EvaluationJudgment.status == "succeeded",
                    )
                ),
                "headline": headline | {"unavailable_reason": reason},
            }
        )
    return out
