"""The pipeline configuration schema and the pure helpers over it (no DB, no network)."""

import json
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.canonical import canonical_hash
from app.config import get_settings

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
        1024, "Output limit per call", True, unit="tokens", ge=1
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
        None, "Minimum score; null keeps every hit", False, ge=0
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
        256, "Output limit for the rewrite", False, unit="tokens", ge=1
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
    max_output_tokens: int = _f(1024, "Output limit", False, unit="tokens", ge=1)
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
def load_catalog() -> dict[str, dict]:
    entries = json.loads(Path(__file__).with_name("model_catalog.json").read_text())
    return {e["id"]: e for e in entries}


@lru_cache
def field_meta() -> dict[str, dict]:
    """Dotted path to the UI/compare metadata of every setting; chunking variants are merged."""
    out: dict[str, dict] = {}
    for group, f in PipelineConfig.model_fields.items():
        variants = get_args(f.annotation) or (f.annotation,)
        for model in variants:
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
    meta, fa, fb = field_meta(), flatten(a), flatten(b)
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
    """Exact cost from configured prices; None when the model has no price (never 0)."""
    price = pricing["models"].get(model_id)
    if price is None:
        return None
    out = Decimal(str(price["output_per_1m"] or 0))
    return (
        Decimal(str(price["input_per_1m"])) * input_tokens + out * output_tokens
    ) / 1_000_000
