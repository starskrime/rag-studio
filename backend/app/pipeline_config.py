"""The pipeline configuration schema, its validator and the profile/version store."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.canonical import canonical_hash
from app.config import get_settings
from app.db import write_with_retry
from app.errors import ApiError
from app.models import (
    ConfigProfile,
    ConfigVersion,
    EmbeddingConnection,
    LocalEmbeddingModel,
    Prompt,
    PromptVersion,
)
from app.prompts import (
    NOTE_MAX_CHARS,
    PromptError,
    PromptNotFound,
    get_default_version_id,
    resolve_prompt_version,
)

SCHEMA_VERSION = 1
_META_KEYS = (
    "unit",
    "prompt_purpose",
    "model_kind",
    "requires",
    "model_field",
    "enabled_when",
)


def _f(default, description: str, idx: bool, **kw):
    """Field with the UI/compare metadata: `idx` is whether a change needs a new index variant."""
    meta = {k: kw.pop(k) for k in _META_KEYS if k in kw}
    extra = {"requires_new_index_variant": idx, **meta}
    if callable(default):
        return Field(
            default_factory=default,
            description=description,
            json_schema_extra=extra,
            **kw,
        )
    return Field(default, description=description, json_schema_extra=extra, **kw)


def _chat_model():
    return get_settings().openai_chat_model


def _model(description: str, **meta):
    return _f(_chat_model, description, True, model_kind="chat", **meta)


class _Group(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


_HI_RES = {"partition.strategy": "hi_res"}


class Partition(_Group):
    strategy: Literal["hi_res", "fast", "ocr_only", "auto"] = _f(
        "hi_res", "unstructured partition strategy", True
    )
    infer_table_structure: bool = _f(
        True, "Infer table structure (hi_res only)", True, enabled_when=_HI_RES
    )
    extract_image_block_types: list[Literal["Image", "Table", "Formula"]] = _f(
        ["Image", "Table"],
        "Element types cropped to images (hi_res only)",
        True,
        enabled_when=_HI_RES,
    )
    languages: list[str] = _f(["eng"], "OCR and partition languages", True)
    hi_res_model_name: str | None = _f(
        None,
        "Layout model name; null keeps the library default (hi_res only)",
        True,
        enabled_when=_HI_RES,
    )
    render_dpi: int = _f(200, "PDF render resolution", True, unit="dpi", ge=1)


class _CharLimits(_Group):
    max_characters: int = _f(
        4000, "Hard chunk size limit", True, unit="characters", ge=1
    )
    new_after_n_chars: int = _f(
        3000, "Soft limit that starts a new chunk", True, unit="characters", ge=1
    )
    overlap: int = _f(
        0, "Overlap when splitting mid-text", True, unit="characters", ge=0
    )

    @model_validator(mode="after")
    def _limits(self):
        if self.new_after_n_chars > self.max_characters:
            raise ValueError("new_after_n_chars must not exceed max_characters")
        if self.overlap >= self.max_characters:
            raise ValueError("overlap must be below max_characters")
        return self


class ChunkTitle(_CharLimits):
    strategy: Literal["title"] = _f("title", "Chunking strategy", True)
    combine_text_under_n_chars: int = _f(
        0, "Merge sections shorter than this", True, unit="characters", ge=0
    )
    multipage_sections: bool = _f(True, "Let a section span pages", True)


class ChunkBasic(_CharLimits):
    """chunk_elements: the title limits without section merging."""

    strategy: Literal["basic"] = _f("basic", "Chunking strategy", True)


class ChunkCount(_Group):
    strategy: Literal["count"] = _f("count", "Chunking strategy", True)
    count_unit: Literal["element", "token"] = _f(
        "element", "What target_count counts", True
    )
    target_count: int = _f(10, "Elements or tokens per chunk", True, unit="count", ge=1)
    overlap: int = _f(
        2, "Overlap in the same unit as target_count", True, unit="count", ge=0
    )
    tokenizer: Literal["cl100k_base", "o200k_base"] = _f(
        "cl100k_base", "tiktoken encoding for token counts", True
    )

    @model_validator(mode="after")
    def _limits(self):
        if self.overlap >= self.target_count:
            raise ValueError("overlap must be below target_count")
        return self


class ChunkRecursive(_Group):
    strategy: Literal["recursive"] = _f("recursive", "Chunking strategy", True)
    chunk_size: int = _f(4000, "Target chunk size", True, unit="characters", ge=1)
    chunk_overlap: int = _f(
        200, "Characters shared by neighbouring chunks", True, unit="characters", ge=0
    )
    separators: list[str] = _f(["\n\n", "\n", " ", ""], "Ordered split points", True)
    keep_separator: bool = _f(True, "Keep the separator in the chunk", True)

    @model_validator(mode="after")
    def _limits(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be below chunk_size")
        return self


class VisualAssociation(_Group):
    policy: Literal["section_proximity", "none"] = _f(
        "section_proximity", "How visuals attach to chunks", True
    )
    crop_padding_pts: int = _f(
        4, "Padding around a visual crop", True, unit="pts", ge=0
    )
    formula_crop_dpi: int = _f(
        110, "Resolution of formula crops", True, unit="dpi", ge=1
    )
    formula_heuristics_enabled: bool = _f(
        True, "Flag equations the layout model missed", True
    )


class Summarization(_Group):
    model: str = _model(
        "Model that writes search text for multimodal chunks",
        requires=["vision", "structured_output"],
    )
    prompt_version_id: str = _f(
        ..., "Pinned search_text prompt version", True, prompt_purpose="search_text"
    )
    temperature: float | None = _f(
        None,
        "Sampling temperature; null uses the model default",
        True,
        ge=0,
        le=2,
        model_field="summarization.model",
    )
    max_output_tokens: int = _f(
        4096, "Output limit per call", True, unit="tokens", ge=1
    )
    concurrency: int = _f(4, "Parallel calls", False, unit="requests", ge=1)
    timeout_s: int = _f(60, "Per-call timeout", False, unit="seconds", ge=1)
    max_retries: int = _f(1, "Retries per call", False, unit="retries", ge=0)
    image_detail: Literal["low", "high", "auto"] = _f(
        "auto", "Vision detail level", True
    )
    include_table_image: bool = _f(True, "Send the table crop with its text", True)
    prefix_section_title: bool = _f(
        False, "Prefix the section title to the search text", True
    )
    max_images_per_chunk: int = _f(
        4, "Images sent per chunk", True, unit="images", ge=1
    )


class Embedding(_Group):
    model: str = _f(
        lambda: get_settings().openai_embedding_model,
        "Embedding model",
        True,
        model_kind="embedding",
    )
    dimensions: int | None = _f(
        None,
        "Shortened vector size; null is the model's native size",
        True,
        unit="dimensions",
        ge=1,
    )
    batch_size: int = _f(100, "Texts per embedding request", False, unit="texts", ge=1)
    concurrency: int = _f(4, "Parallel requests", False, unit="requests", ge=1)
    timeout_s: int = _f(60, "Per-request timeout", False, unit="seconds", ge=1)
    max_retries: int = _f(1, "Retries per request", False, unit="retries", ge=0)


class VectorIndex(_Group):
    distance_metric: Literal["cosine", "l2", "ip"] = _f(
        "cosine", "Chroma hnsw space", True
    )
    ef_construction: int = _f(100, "hnsw build-time candidate list size", True, ge=1)
    max_neighbors: int = _f(16, "hnsw links per node (M)", True, ge=1)
    ef_search: int = _f(100, "hnsw query-time candidate list size", True, ge=1)


class Retrieval(_Group):
    top_k: int = _f(8, "Chunks returned", False, unit="chunks", ge=1)
    score_threshold: float | None = _f(
        None,
        "Maximum Chroma distance; hits farther away are dropped; null keeps every hit",
        False,
        ge=0,
    )
    rewrite_enabled: bool = _f(
        False, "Rewrite follow-ups into standalone queries", False
    )
    rewrite_prompt_version_id: str = _f(
        ...,
        "Pinned query_rewrite prompt version",
        False,
        prompt_purpose="query_rewrite",
    )
    rewrite_model: str = _f(
        _chat_model, "Model that rewrites queries", False, model_kind="chat"
    )
    rewrite_temperature: float | None = _f(
        None,
        "Sampling temperature; null uses the model default",
        False,
        ge=0,
        le=2,
        model_field="retrieval.rewrite_model",
    )
    rewrite_max_output_tokens: int = _f(
        4096, "Output limit for the rewrite", False, unit="tokens", ge=1
    )
    history_turns: int = _f(
        4, "Conversation turns given to the rewrite", False, unit="turns", ge=0
    )
    history_max_tokens: int = _f(
        1000, "Token cap on that history", False, unit="tokens", ge=0
    )
    context_token_budget: int = _f(
        8000, "Token cap on evidence text", False, unit="tokens", ge=1
    )
    image_budget: int = _f(
        4, "Images attached to the answer call", False, unit="images", ge=0
    )
    image_detail: Literal["low", "high", "auto"] = _f(
        "auto", "Vision detail level", False
    )


class Generation(_Group):
    model: str = _model("Answer model", requires=["vision"])
    prompt_version_id: str = _f(
        ..., "Pinned answer prompt version", False, prompt_purpose="answer"
    )
    temperature: float | None = _f(
        None,
        "Sampling temperature; null uses the model default",
        False,
        ge=0,
        le=2,
        model_field="generation.model",
    )
    max_output_tokens: int = _f(4096, "Output limit", False, unit="tokens", ge=1)
    timeout_s: int = _f(60, "Call timeout", False, unit="seconds", ge=1)
    max_retries: int = _f(1, "Retries per call", False, unit="retries", ge=0)
    history_messages: int = _f(
        6, "Past messages sent with the question", False, unit="messages", ge=0
    )


class Evaluation(_Group):
    judge_model: str = _f(
        _chat_model,
        "Judge model",
        False,
        model_kind="chat",
        requires=["structured_output"],
    )
    prompt_version_id: str = _f(
        ..., "Pinned eval_judge prompt version", False, prompt_purpose="eval_judge"
    )
    rubric: str = _f("", "Free-text rubric given to the judge", False)
    judge_include_images: bool = _f(False, "Show the judge the evidence images", False)
    concurrency: int = _f(4, "Parallel judge calls", False, unit="requests", ge=1)
    budget: float | None = _f(
        None, "Spend cap in the pricing currency; null is no cap", False, ge=0
    )
    case_concurrency: int = _f(
        2, "Parallel questions per experiment", False, unit="cases", ge=1
    )
    max_llm_calls: int = _f(
        500, "Stop an experiment after this many LLM calls", False, unit="calls", ge=1
    )


class ModelPrice(_Group):
    input_per_1m: float = Field(ge=0)
    output_per_1m: float | None = Field(None, ge=0)


class Pricing(_Group):
    currency: str = _f("USD", "Currency of the prices below", False)
    models: dict[str, ModelPrice] = _f(
        {}, "Price per model id; embedding models have no output price", False
    )


Chunking = Annotated[
    ChunkTitle | ChunkCount | ChunkRecursive | ChunkBasic,
    Field(discriminator="strategy"),
]


class PipelineConfig(_Group):
    partition: Partition = Field(default_factory=Partition)
    chunking: Chunking = Field(default_factory=ChunkTitle)
    visual_association: VisualAssociation = Field(default_factory=VisualAssociation)
    summarization: Summarization
    embedding: Embedding = Field(default_factory=Embedding)
    vector_index: VectorIndex = Field(default_factory=VectorIndex)
    retrieval: Retrieval
    generation: Generation
    evaluation: Evaluation
    pricing: Pricing = Field(default_factory=Pricing)

    @model_validator(mode="after")
    def _enabled_when(self):
        flat = flatten(self.model_dump())
        for path, m in field_meta().items():
            for cond, wanted in (m["enabled_when"] or {}).items():
                if path in flat and flat[cond] != wanted and flat[path] != m["default"]:
                    raise ValueError(f"{path} requires {cond} {wanted}")
        return self


@lru_cache
def static_catalog() -> dict[str, dict]:
    entries = json.loads(Path(__file__).with_name("model_catalog.json").read_text())
    return {e["id"]: e for e in entries}


def load_catalog(session: Session) -> dict[str, dict]:
    """The static OpenAI catalog, every downloaded (ready) local model and every embedding connection."""
    rows = session.scalars(
        select(LocalEmbeddingModel).where(LocalEmbeddingModel.status == "ready")
    )
    # No catalog price: estimate_cost treats hf: models as free and the UI says "local, no API cost".
    local = {
        r.catalog_id: {
            "id": r.catalog_id,
            "kind": "embedding",
            "runtime": "llama.cpp",
            "repo_id": r.repo_id,
            "revision": r.revision,
            "dimensions": r.dimensions,
            "max_input_tokens": r.max_input_tokens,
            "query_prefix": r.query_prefix,
            "document_prefix": r.document_prefix,
            "supports_dimensions": False,
            "verified": True,
            "source_url": f"https://huggingface.co/{r.repo_id}/tree/{r.revision}",
        }
        for r in rows
    }
    # The connection's key stays in its row: the catalog reaches responses and snapshots.
    conns = {
        f"conn:{c.name}": {
            "id": f"conn:{c.name}",
            "kind": "embedding",
            "runtime": "openai-compatible",
            "base_url": c.base_url,
            "model": c.model,
            "dimensions": c.dimensions,
            "max_input_tokens": c.max_input_tokens,
            "supports_dimensions": False,
            "verified": True,
        }
        for c in session.scalars(select(EmbeddingConnection))
    }
    return {**static_catalog(), **local, **conns}


@lru_cache
def field_meta(strategy: str | None = None) -> dict[str, dict]:
    """Dotted path to the UI/compare metadata of every setting.

    Without a strategy the chunking variants are merged (last wins); with one, only that strategy's own fields.
    """
    out: dict[str, dict] = {}
    for group, f in PipelineConfig.model_fields.items():
        variants = get_args(f.annotation) or (f.annotation,)
        for model in variants:
            if (
                strategy
                and group == "chunking"
                and model.model_fields["strategy"].default != strategy
            ):
                continue
            props = model.model_json_schema()["properties"]
            for name, field in model.model_fields.items():
                prop = props[name]
                branch = next(
                    (b for b in prop.get("anyOf", []) if b.get("type") != "null"), {}
                )
                prop = {**prop, **branch}
                m = {
                    "group": group,
                    "name": name,
                    "type": prop.get("type"),
                    "enum": prop.get("enum"),
                    "minimum": prop.get("minimum"),
                    "maximum": prop.get("maximum"),
                    **{
                        k: prop.get(k)
                        for k in (
                            "title",
                            "description",
                            "unit",
                            "requires_new_index_variant",
                            *_META_KEYS[1:],
                        )
                    },
                }
                if not field.is_required():
                    m["default"] = field.get_default(call_default_factory=True)
                out[f"{group}.{name}"] = m
        if len(variants) > 1:
            out[f"{group}.strategy"]["enum"] = [
                v.model_fields["strategy"].default for v in variants
            ]
    return out


def overlay(base: dict, partial: dict) -> dict:
    """Recursive merge; a dict that names a `strategy` replaces the base group instead of merging."""
    out = dict(base)
    for k, v in partial.items():
        merge = (
            isinstance(v, dict)
            and "strategy" not in v
            and isinstance(base.get(k), dict)
        )
        out[k] = overlay(base[k], v) if merge else v
    return out


def flatten(node: dict, prefix: str = "") -> dict[str, object]:
    """Dotted leaf paths; lists and pricing.models entries are leaves."""
    out: dict[str, object] = {}
    for k, v in node.items():
        path = f"{prefix}{k}"
        if isinstance(v, dict) and not path.startswith("pricing.models."):
            out |= flatten(v, f"{path}.")
        else:
            out[path] = v
    return out


def compare_configs(a: dict, b: dict) -> dict:
    meta = field_meta(a["chunking"]["strategy"]) | field_meta(b["chunking"]["strategy"])
    fa, fb = flatten(a), flatten(b)
    changes = [
        {
            "path": p,
            "group": p.split(".")[0],
            "a": fa.get(p),
            "b": fb.get(p),
            "unit": meta.get(p, {}).get("unit"),
            "requires_new_index_variant": bool(
                meta.get(p, {}).get("requires_new_index_variant")
            ),
        }
        for p in sorted(fa.keys() | fb.keys())
        if fa.get(p) != fb.get(p)
    ]
    return {
        "changes": changes,
        "requires_new_index_variant": any(
            c["requires_new_index_variant"] for c in changes
        ),
    }


def index_variant_key(
    effective: dict,
    *,
    search_text_version_id: str,
    search_text_hash: str,
    diagnostic: str | None,
) -> str:
    """Hash of everything that decides what an index holds: flagged settings, the search_text prompt, the diagnostic."""
    meta = field_meta()
    flagged = {
        p: v
        for p, v in flatten(effective).items()
        if meta.get(p, {}).get("requires_new_index_variant")
    }
    return canonical_hash(
        {
            "settings": flagged,
            "search_text": {
                "version_id": search_text_version_id,
                "hash": search_text_hash,
            },
            "diagnostic": diagnostic,
        }
    )


def estimate_cost(
    pricing: dict, model_id: str, input_tokens: int, output_tokens: int = 0
) -> Decimal | None:
    """Exact cost from configured prices; 0 for local (hf:) and connection (conn:) models; None when a paid model has no price."""
    if model_id.startswith(("hf:", "conn:")):
        return Decimal(0)
    price = pricing["models"].get(model_id)
    if price is None:
        return None
    out = Decimal(str(price["output_per_1m"] or 0))
    return (
        Decimal(str(price["input_per_1m"])) * input_tokens + out * output_tokens
    ) / 1_000_000


class ConfigCheck(BaseModel):
    valid: bool
    errors: list[dict[str, str]]
    warnings: list[dict[str, str]]
    resolved: dict | None
    disabled_fields: list[dict[str, str]]


def check_config(session: Session, data: dict) -> ConfigCheck:
    """The one validator: schema, catalog, capabilities, ceilings, prompt selectors."""
    try:
        resolved = PipelineConfig.model_validate(data).model_dump(mode="json")
    except ValidationError as exc:
        errors = [
            {
                "path": ".".join(map(str, e["loc"])),
                "message": e["msg"][:200],
                "code": e["type"],
            }
            for e in exc.errors()
        ]
        return ConfigCheck(
            valid=False, errors=errors, warnings=[], resolved=None, disabled_fields=[]
        )
    settings, catalog, flat = get_settings(), load_catalog(session), flatten(resolved)
    errors, warnings, disabled = [], [], []

    def error(path: str, code: str, message: str) -> None:
        errors.append({"path": path, "code": code, "message": message[:200]})

    for path, m in field_meta().items():
        if path not in flat:
            continue
        value = flat[path]
        if m["model_kind"]:
            entry = catalog.get(value)
            if entry is None or entry["kind"] != m["model_kind"]:
                error(
                    path,
                    "unknown_model",
                    f"{value} is not a {m['model_kind']} model in the model catalog.",
                )
                continue
            for need in m["requires"] or []:
                if not entry[need]:
                    error(
                        path,
                        "missing_capability",
                        f"{value} lacks {need} support in the model catalog.",
                    )
            if not entry["verified"]:
                warnings.append(
                    {
                        "path": path,
                        "message": f"{value} is not verified in the model catalog.",
                    }
                )
            if value not in resolved["pricing"]["models"]:
                warnings.append(
                    {
                        "path": path,
                        "message": f"No price for {value}: cost unavailable.",
                    }
                )
        if m["model_field"]:
            entry = catalog.get(flat[m["model_field"]])
            if entry and not entry["supports_temperature"]:
                disabled.append(
                    {
                        "path": path,
                        "reason": f"{flat[m['model_field']]} takes no temperature.",
                    }
                )
                if value is not None:
                    error(
                        path,
                        "temperature_unsupported",
                        f"{flat[m['model_field']]} takes no temperature; use null.",
                    )
        if path.endswith("concurrency") and value > settings.max_concurrency:
            error(
                path,
                "above_ceiling",
                f"Above the deployment ceiling MAX_CONCURRENCY={settings.max_concurrency}.",
            )
        if path.endswith("dpi") and value > settings.max_render_dpi:
            error(
                path,
                "above_ceiling",
                f"Above the deployment ceiling MAX_RENDER_DPI={settings.max_render_dpi}.",
            )
        if m["prompt_purpose"]:
            try:
                resolve_prompt_version(session, value, purpose=m["prompt_purpose"])
            except PromptNotFound:
                error(
                    path,
                    "unknown_prompt_version",
                    f"Prompt version {value[:80]} does not exist.",
                )
            except PromptError:
                error(
                    path,
                    "purpose_mismatch",
                    f"Expected a {m['prompt_purpose']} prompt version.",
                )
            else:
                prompt = session.get(
                    Prompt, session.get(PromptVersion, value).prompt_id
                )
                if prompt.archived_at is not None:
                    error(path, "prompt_archived", f"Prompt {prompt.name} is archived.")
    dims = catalog.get(resolved["embedding"]["model"])
    if (
        resolved["embedding"]["dimensions"] is not None
        and dims
        and not dims["supports_dimensions"]
    ):
        error(
            "embedding.dimensions",
            "dimensions_unsupported",
            f"{resolved['embedding']['model']} takes no dimensions setting.",
        )
    return ConfigCheck(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        resolved=resolved,
        disabled_fields=disabled,
    )


def default_config(session: Session) -> dict:
    """Schema defaults with env model ids and each selector set to its purpose default."""
    data: dict[str, dict] = {}
    for path, m in field_meta().items():
        if m["prompt_purpose"]:
            group, name = path.split(".")
            data.setdefault(group, {})[name] = get_default_version_id(
                session, m["prompt_purpose"]
            )
    return PipelineConfig.model_validate(data).model_dump(mode="json")


def resolve_effective(
    session: Session, config_version_id: str | None, groups: dict
) -> dict:
    """The validated effective config: the version (or the defaults) with the given group overrides on top."""
    if config_version_id is None:
        base = default_config(session)
    elif (version := session.get(ConfigVersion, config_version_id)) is None:
        raise not_found("The config version")
    else:
        base = version.effective
    check = check_config(
        session, overlay(base, {k: v for k, v in groups.items() if v is not None})
    )
    if not check.valid:
        raise ApiError(
            "validation_error", "The settings are invalid.", 422, check.errors
        )
    return check.resolved


def not_found(what: str) -> ApiError:
    return ApiError("not_found", f"{what} does not exist.", 404)


def _latest(session: Session, profile_id: str) -> ConfigVersion:
    latest = session.scalar(
        select(ConfigVersion)
        .where(ConfigVersion.profile_id == profile_id)
        .order_by(ConfigVersion.revision.desc())
    )
    if latest is None:
        raise not_found("The profile")
    return latest


def latest_default_version(session: Session) -> ConfigVersion:
    """The newest version of the `default` profile (what an upload runs with)."""
    return _latest(
        session,
        session.scalar(select(ConfigProfile.id).where(ConfigProfile.name == "default")),
    )


def _version_hash(effective: dict) -> str:
    return canonical_hash({"schema_version": SCHEMA_VERSION, "effective": effective})


def _validated(session: Session, data: dict) -> dict:
    check = check_config(session, data)
    if not check.valid:
        raise ApiError(
            "validation_error", "The configuration is invalid.", 422, check.errors
        )
    return check.resolved


def _add_version(
    session: Session,
    profile_id: str,
    effective: dict,
    *,
    revision: int,
    parent_id: str | None,
    note: str | None,
) -> ConfigVersion:
    version = ConfigVersion(
        profile_id=profile_id,
        revision=revision,
        parent_version_id=parent_id,
        effective=effective,
        hash=_version_hash(effective),
        schema_version=SCHEMA_VERSION,
        note=note,
        created_at=datetime.now(UTC),
    )
    session.add(version)
    session.flush()
    return version


def _new_profile(session: Session, name: str, parent_id: str | None) -> ConfigProfile:
    if session.scalar(select(ConfigProfile.id).where(ConfigProfile.name == name)):
        raise ApiError("profile_name_taken", f"A profile named {name} exists.", 409)
    profile = ConfigProfile(
        name=name, parent_profile_id=parent_id, created_at=datetime.now(UTC)
    )
    session.add(profile)
    session.flush()
    return profile


def create_profile(
    session: Session, name: str, effective: dict | None = None
) -> ConfigVersion:
    """A profile whose revision 1 is the request overlaid on the defaults."""
    resolved = _validated(session, overlay(default_config(session), effective or {}))
    profile = _new_profile(session, name, None)
    return _add_version(
        session, profile.id, resolved, revision=1, parent_id=None, note=None
    )


def save_version(
    session: Session,
    profile_id: str,
    *,
    effective: dict,
    note: str | None,
    parent_revision: int,
) -> tuple[ConfigVersion, bool]:
    """Append the next revision; identical content returns the latest row (created=False)."""
    latest = _latest(session, profile_id)
    if parent_revision != latest.revision:
        raise ApiError(
            "revision_conflict", "The profile changed since the editor loaded it.", 409
        )
    if note is not None and len(note) > NOTE_MAX_CHARS:
        raise ApiError(
            "validation_error",
            f"The note exceeds {NOTE_MAX_CHARS} characters.",
            422,
            [{"path": "note", "code": "too_long", "message": "Note is too long."}],
        )
    resolved = _validated(session, effective)
    if _version_hash(resolved) == latest.hash:
        return latest, False
    version = _add_version(
        session,
        profile_id,
        resolved,
        revision=latest.revision + 1,
        parent_id=latest.id,
        note=note,
    )
    return version, True


def clone_profile(
    session: Session, profile_id: str, name: str, from_revision: int | None = None
) -> ConfigVersion:
    """A new profile starting from a revision, revalidated so a stale selector fails loudly."""
    query = select(ConfigVersion).where(ConfigVersion.profile_id == profile_id)
    if from_revision is not None:
        query = query.where(ConfigVersion.revision == from_revision)
    source = session.scalar(query.order_by(ConfigVersion.revision.desc()))
    if source is None:
        raise not_found("The profile revision")
    resolved = _validated(session, source.effective)
    profile = _new_profile(session, name, profile_id)
    return _add_version(
        session, profile.id, resolved, revision=1, parent_id=source.id, note=None
    )


def reset_profile(session: Session, profile_id: str) -> tuple[ConfigVersion, bool]:
    """Append a revision equal to the defaults; history stays."""
    return save_version(
        session,
        profile_id,
        effective=default_config(session),
        note="Reset to defaults",
        parent_revision=_latest(session, profile_id).revision,
    )


def seed_default_profile() -> None:
    """Create the `default` profile once, in one write transaction; an existing one is untouched."""

    def seed(session: Session) -> None:
        if not session.scalar(
            select(ConfigProfile.id).where(ConfigProfile.name == "default")
        ):
            create_profile(session, "default")

    write_with_retry(seed)
