from datetime import UTC, datetime
from importlib import metadata
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.canonical import canonical_hash, canonical_json
from app.config import get_settings
from app.errors import ApiError
from app.models import (
    ConfigVersion,
    Document,
    DocumentVersion,
    IndexVariant,
    PromptVersion,
    RunSnapshot,
)
from app.pipeline_config import (
    SCHEMA_VERSION,
    check_config,
    field_meta,
    flatten,
    index_variant_key,
    load_catalog,
    overlay,
)
from app.prompts import PromptError, PromptNotFound, resolve_prompt_version

SNAPSHOT_SCHEMA_VERSION = 1
Kind = Literal["ingestion", "retrieval", "generation", "judge"]
KIND_GROUPS = {
    "ingestion": (
        "partition",
        "chunking",
        "visual_association",
        "summarization",
        "embedding",
        "vector_index",
        "pricing",
    ),
    "retrieval": ("embedding", "vector_index", "retrieval", "pricing"),
    "generation": ("retrieval", "generation", "pricing"),
    "judge": (
        "evaluation",
        "generation",
        "pricing",
    ),  # generation: the judge call's timeout and retries
}
KIND_PROMPTS = {
    "ingestion": ("search_text",),
    "retrieval": ("query_rewrite",),
    "generation": ("answer",),
    "judge": ("eval_judge",),
}
_EMBEDDING = ("embedding", "model", ("dimensions",))
_CHAT_PARAMS = ("temperature", "max_output_tokens")
# role -> (config group, model field, the group's parameter fields applied to that model)
MODEL_ROLES = {
    "ingestion": {
        "summarization": (
            "summarization",
            "model",
            (*_CHAT_PARAMS, "image_detail", "max_images_per_chunk"),
        ),
        "embedding": _EMBEDDING,
    },
    "retrieval": {
        "embedding": _EMBEDDING,
        "rewrite": (
            "retrieval",
            "rewrite_model",
            ("rewrite_temperature", "rewrite_max_output_tokens"),
        ),
    },
    "generation": {"generation": ("generation", "model", _CHAT_PARAMS)},
    "judge": {"judge": ("evaluation", "judge_model", ("judge_include_images",))},
}
DEPENDENCIES = (
    "unstructured",
    "unstructured-inference",
    "pymupdf",
    "langchain-core",
    "langchain-openai",
    "langchain-text-splitters",
    "langchain-chroma",
    "chromadb",
    "openai",
    "tiktoken",
    "celery",
    "sqlalchemy",
    "pydantic",
    "fastapi",
)


def dependency_versions() -> dict[str, str | None]:
    """Installed versions; a package this image does not carry is null."""
    versions = {}
    for name in DEPENDENCIES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


class SetupOverrides(BaseModel):
    """The only config groups a run or a preview may override; values are checked by `check_config`."""

    model_config = ConfigDict(extra="forbid")

    partition: dict | None = None
    chunking: dict | None = None
    visual_association: dict | None = None
    embedding: dict | None = None


def _invalid(code: str, message: str) -> ApiError:
    return ApiError(code, message, 422)


def build_snapshot(
    session: Session,
    *,
    kind: Kind,
    config_version_id: str,
    prompt_version_ids: dict[str, str] | None = None,
    document_version_id: str | None = None,
    index_variant_id: str | None = None,
    overrides: dict | None = None,
    diagnostic: str | None = None,
) -> tuple[dict, str]:
    """The canonical dict and its hash; reads only, built from allowlisted fields."""
    if diagnostic not in (None, "raw_text_only"):
        raise ValueError(f"unknown diagnostic {diagnostic!r}")
    version = session.get(ConfigVersion, config_version_id)
    if version is None:
        raise ApiError("not_found", "The config version does not exist.", 404)
    if (kind == "ingestion") != (document_version_id is not None):
        raise _invalid(
            "document_version_required",
            "Ingestion needs a document_version_id; other kinds take none.",
        )
    if (kind == "retrieval") != (index_variant_id is not None):
        raise _invalid(
            "index_variant_required",
            "Retrieval needs an index_variant_id; other kinds take none.",
        )
    variant = session.get(IndexVariant, index_variant_id) if index_variant_id else None
    if index_variant_id and variant is None:
        raise ApiError(
            "index_variant_not_found", "The index variant does not exist.", 404
        )
    prompt_version_ids = prompt_version_ids or {}
    if not set(prompt_version_ids) <= set(KIND_PROMPTS[kind]):
        raise _invalid(
            "unknown_purpose", f"A {kind} snapshot pins only its own prompts."
        )
    selector_paths = {
        m["prompt_purpose"]: path
        for path, m in field_meta().items()
        if m["prompt_purpose"]
    }
    # A pin overrides its selector, so it is checked and hashed like any override.
    for purpose, version_id in prompt_version_ids.items():
        group, name = selector_paths[purpose].split(".")
        overrides = overlay(overrides or {}, {group: {name: version_id}})
    effective = version.effective
    if overrides:
        check = check_config(session, overlay(effective, overrides))
        if not check.valid:
            raise ApiError(
                "validation_error", "The overrides are invalid.", 422, check.errors
            )
        effective = check.resolved
    if variant:
        # Queries embed with the variant's model, whatever the config names now.
        effective = overlay(
            effective,
            {
                "embedding": {
                    "model": variant.embedding_model,
                    "dimensions": variant.embedding_dimensions,
                }
            },
        )
    flat = flatten(effective)
    prompts = {}
    for purpose in KIND_PROMPTS[kind]:
        version_id = flat[selector_paths[purpose]]
        try:
            data = resolve_prompt_version(session, version_id, purpose=purpose)
        except (PromptNotFound, PromptError) as exc:
            raise _invalid(
                "invalid_prompt_version",
                f"{purpose} version {version_id[:80]} is not usable.",
            ) from exc
        stored = session.get(PromptVersion, data.id)
        prompts[purpose] = {
            "prompt_id": stored.prompt_id,
            "version_id": data.id,
            "revision": stored.revision,
            "hash": data.content_hash,
            "template": data.template,
            "variable_schema": data.variable_schema,
        }
    catalog = load_catalog(session)
    models = {}
    for role, (group, field, params) in MODEL_ROLES[kind].items():
        model_id = effective[group][field]
        models[role] = {
            "id": model_id,
            "applied_params": {p: effective[group][p] for p in params},
            "capabilities": catalog.get(model_id),
        }
    source = None
    if document_version_id:
        doc_version = session.get(DocumentVersion, document_version_id)
        if doc_version is None:
            raise ApiError("not_found", "The document version does not exist.", 404)
        document = session.get(Document, doc_version.document_id)
        source = {
            "document_id": document.id,
            "document_version_id": doc_version.id,
            "sha256": document.checksum,  # app/storage.py hashes uploads with sha256
            "page_count": document.page_count,
        }
    groups = {g: effective[g] for g in KIND_GROUPS[kind]}
    used = {m["id"] for m in models.values()}
    pricing = {
        "currency": effective["pricing"]["currency"],
        "models": {
            k: v for k, v in effective["pricing"]["models"].items() if k in used
        },
    }
    canonical = {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "kind": kind,
        "config": {
            "profile_id": version.profile_id,
            "version_id": version.id,
            "revision": version.revision,
            "hash": version.hash,
            "effective": groups,
        },
        "overrides": overrides or None,
        "prompts": prompts,
        "models": models,
        "pricing": pricing,
        "source": source,
        "index_variant_id": index_variant_id,
        "diagnostic": diagnostic,
        "code": {"git_revision": get_settings().git_revision},
        "dependencies": dependency_versions(),
        "schema_versions": {
            "config": SCHEMA_VERSION,
            "snapshot": SNAPSHOT_SCHEMA_VERSION,
            "db_migration_head": session.scalar(
                text("SELECT version_num FROM alembic_version")
            ),
        },
    }
    if kind == "ingestion":
        canonical["index_variant_key"] = index_variant_key(
            groups,
            search_text_version_id=prompts["search_text"]["version_id"],
            search_text_hash=prompts["search_text"]["hash"],
            diagnostic=diagnostic,
        )
    key = get_settings().openai_api_key.get_secret_value()
    if key and key in canonical_json(canonical):
        raise RuntimeError("A snapshot would have stored the API key; refusing.")
    return canonical, canonical_hash(canonical)


def create_snapshot(session: Session, **inputs) -> RunSnapshot:
    """Freeze one run's inputs in the caller's transaction; identical inputs share a row."""
    canonical, digest = build_snapshot(session, **inputs)
    existing = session.scalar(
        select(RunSnapshot).where(
            RunSnapshot.kind == inputs["kind"], RunSnapshot.hash == digest
        )
    )
    if existing:
        return existing
    snapshot = RunSnapshot(
        kind=inputs["kind"],
        canonical=canonical,
        hash=digest,
        created_at=datetime.now(UTC),
    )
    session.add(snapshot)
    session.flush()
    return snapshot
