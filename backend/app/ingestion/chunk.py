"""Chunking strategies over one text segment: plain functions in a dict, each returning drafts with provenance.

A segment is a list of enriched element dicts (T08) that flow as text. Every draft keeps the source
element ids, pages and boxes; split parts record the slice of the element text they are, so
`element_text[char_start:char_end]` equals the chunk text, or `offsets_verified` is false.
"""

import hashlib
import json
import re
import uuid
from collections import Counter
from datetime import UTC, datetime
from importlib.metadata import version

import tiktoken
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pydantic import BaseModel
from sqlalchemy import delete, select, update
from unstructured.chunking.basic import chunk_elements
from unstructured.chunking.title import chunk_by_title
from unstructured.staging.base import elements_from_dicts

from app.canonical import canonical_hash
from app.db import session_scope
from app.ingestion.pipeline import STAGES, StageContext, StageError, StageResult
from app.models import Artifact, Chunk
from app.storage import safe_path


class SourceRef(BaseModel):
    element_id: str
    char_start: int | None = None
    char_end: int | None = None
    split_index: int = 0
    offsets_verified: bool = True
    doc_char_start: int | None = None
    doc_char_end: int | None = None


class ChunkDraft(BaseModel):
    ordinal: int = 0
    strategy: str = ""
    section_title: str | None = None
    section_path: list[str] = []
    original_text: str
    pages: list[int] = []
    page_start: int | None = None
    page_end: int | None = None
    source_elements: list[SourceRef]
    asset_refs: list[dict] = []
    table_html: str | None = None
    bboxes: list[dict] = []
    association: list[dict] = []
    status: str = "ok"
    skip_reason: str | None = None
    content_hash: str = ""


def section_paths(elements: list[dict]) -> dict[str, list[str]]:
    """Title stack in force at each element, nested by category_depth (missing is 0)."""
    stack, out = [], {}
    for e in elements:
        if e["category"] == "Title":
            del stack[e.get("category_depth") or 0 :]
            stack.append(e["text"].strip())
        out[e["element_id"]] = list(stack)
    return out


def _draft(text: str, refs: list[SourceRef], by_id: dict[str, dict]) -> ChunkDraft:
    els = [by_id[r.element_id] for r in refs]
    pages = sorted({e["page_number"] for e in els if e["page_number"] is not None})
    return ChunkDraft(
        original_text=text,
        pages=pages,
        page_start=pages[0] if pages else None,
        page_end=pages[-1] if pages else None,
        source_elements=refs,
        bboxes=[
            {
                "element_id": e["element_id"],
                "page": e["page_number"],
                "bbox_pts": e["bbox_pts"],
            }
            for e in els
            if e.get("bbox_pts")
        ],
    )


def _ref(
    e: dict, a: int, b: int, split_index: int = 0, verified: bool = True
) -> SourceRef:
    """Reference to `e["text"][a:b]`; no offsets at all when they cannot be verified."""
    base = (e.get("char_offset") or [None])[0]
    if not verified:
        return SourceRef(element_id=e["element_id"], offsets_verified=False)
    return SourceRef(
        element_id=e["element_id"],
        char_start=a,
        char_end=b,
        split_index=split_index,
        doc_char_start=None if base is None else base + a,
        doc_char_end=None if base is None else base + b,
    )


def _stream(segment: list[dict]) -> tuple[str, list[tuple[int, int, dict]]]:
    """Element texts joined with a blank line, and each element's span in the joined text."""
    spans, pos = [], 0
    for e in segment:
        spans.append((pos, pos + len(e["text"]), e))
        pos += len(e["text"]) + 2
    return "\n\n".join(e["text"] for e in segment), spans


def _from_ranges(
    segment: list[dict], ranges: list[tuple[int, int, str]]
) -> list[ChunkDraft]:
    """Drafts for (a, b, text): verified only when stream[a:b] is exactly the chunk text."""
    stream, spans = _stream(segment)
    by_id = {e["element_id"]: e for e in segment}
    parts, drafts = Counter(), []
    for a, b, text in ranges:
        verified = stream[a:b] == text
        refs = []
        for s, e_end, e in spans:
            if s < b and e_end > a:
                lo, hi = max(a, s) - s, min(b, e_end) - s
                whole = lo == 0 and hi == len(e["text"])
                refs.append(
                    _ref(e, lo, hi, 0 if whole else parts[e["element_id"]], verified)
                )
                parts[e["element_id"]] += not whole
        drafts.append(_draft(text, refs, by_id))
    return drafts


def _native(segment: list[dict], chunker, **kwargs) -> list[ChunkDraft]:
    """Run an Unstructured chunker and map each chunk back to its original elements."""
    by_id = {e["element_id"]: e for e in segment}
    elements = elements_from_dicts(
        [
            {
                "type": e["category"],
                "element_id": e["element_id"],
                "text": e["text"],
                "metadata": {
                    "page_number": e["page_number"],
                    "parent_id": e["parent_id"],
                    **(
                        {"category_depth": e["category_depth"]}
                        if e.get("category_depth") is not None
                        else {}
                    ),
                },
            }
            for e in segment
        ]
    )
    cursors, parts, drafts = {}, Counter(), []
    for chunk in chunker(elements, include_orig_elements=True, **kwargs):
        origs = chunk.metadata.orig_elements
        if len(origs) == 1 and origs[0].text != chunk.text:
            e = by_id[origs[0].id]
            start = e["text"].find(chunk.text, cursors.get(e["element_id"], 0))
            if start < 0:
                refs = [_ref(e, 0, 0, verified=False)]
            else:
                cursors[e["element_id"]] = start + 1
                refs = [_ref(e, start, start + len(chunk.text), parts[e["element_id"]])]
                parts[e["element_id"]] += 1
        else:
            refs = [_ref(by_id[o.id], 0, len(o.text)) for o in origs]
        drafts.append(_draft(chunk.text, refs, by_id))
    return drafts


def by_title(segment: list[dict], p: dict) -> list[ChunkDraft]:
    return _native(
        segment,
        chunk_by_title,
        max_characters=p["max_characters"],
        new_after_n_chars=p["new_after_n_chars"],
        combine_text_under_n_chars=p["combine_text_under_n_chars"],
        multipage_sections=p["multipage_sections"],
        overlap=p["overlap"],
    )


def by_basic(segment: list[dict], p: dict) -> list[ChunkDraft]:
    return _native(
        segment,
        chunk_elements,
        max_characters=p["max_characters"],
        new_after_n_chars=p["new_after_n_chars"],
        overlap=p["overlap"],
    )


def by_count(segment: list[dict], p: dict) -> list[ChunkDraft]:
    """Windows of `target_count` elements or tokens, advancing by target_count - overlap."""
    if not segment:
        return []
    stream, spans = _stream(segment)
    if p["count_unit"] == "element":
        starts = [s for s, _, _ in spans] + [len(stream)]
        ends = [e for _, e, _ in spans]
        n, cut = len(spans), lambda a, b: (starts[a], ends[b - 1])
    else:
        encoding = tiktoken.get_encoding(p["tokenizer"])
        # offsets are each token's character start, so a window is an exact slice (no decode round trip)
        _, offsets = encoding.decode_with_offsets(encoding.encode(stream))
        n, cut = (
            len(offsets),
            lambda a, b: (offsets[a], offsets[b] if b < n else len(stream)),
        )
    ranges, a = [], 0
    while True:
        b = min(a + p["target_count"], n)
        start, end = cut(a, b)
        ranges.append((start, end, stream[start:end]))
        if b == n:
            break
        a += p["target_count"] - p["overlap"]
    return _from_ranges(segment, ranges)


def by_recursive(segment: list[dict], p: dict) -> list[ChunkDraft]:
    """LangChain splitter over the stream; start_index is trusted only after checking the slice."""
    stream, _ = _stream(segment)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=p["chunk_size"],
        chunk_overlap=p["chunk_overlap"],
        separators=p["separators"],
        keep_separator=p["keep_separator"],
        add_start_index=True,
    )
    ranges, cursor = [], 0
    for doc in splitter.create_documents([stream]):
        text, start = doc.page_content, doc.metadata["start_index"]
        if stream[start : start + len(text)] != text:
            start = stream.find(text, cursor)
        if start < 0:  # cannot be placed: keep the text, guess the elements, flag it
            start = cursor
        ranges.append((start, start + len(text), text))
        cursor = start + 1
    return _from_ranges(segment, ranges)


STRATEGIES = {
    "title": by_title,
    "basic": by_basic,
    "count": by_count,
    "recursive": by_recursive,
}


_CAPTION = re.compile(r"(Figure|Fig\.|Table)\s*\d+")


def _kind(e: dict) -> str:
    """Role of an element: table, visual (image-flagged, or no text but assets), flow text, or empty."""
    text = e["text"].strip()
    if e["modality"]["table"]:
        return "table"
    if e["asset_ids"] and (e["modality"]["image"] or not text):
        return "visual"
    if (
        e["modality"]["image"] and not text
    ):  # image-flagged without an asset: still visual (spec 3.2)
        return "visual"
    return "flow" if text else "empty"


def _assets(e: dict, assets: dict, role: str) -> list[dict]:
    return [
        {
            "artifact_id": i,
            "kind": assets[i]["kind"],
            "sha256": assets[i]["sha256"],
            "element_id": e["element_id"],
            "role": role,
        }
        for i in e["asset_ids"]
    ]


def _note(element_id: str, method: str, policy: str, anchors: list[str], reason: str):
    return {
        "element_id": element_id,
        "method": method,
        "policy": policy,
        "anchor_element_ids": anchors,
        "reason": reason,
    }


def _gap(a: dict, b: dict) -> float | None:
    """Vertical distance in points between two boxes on one page (0 when they overlap)."""
    if a["page_number"] != b["page_number"] or not a["bbox_pts"] or not b["bbox_pts"]:
        return None
    return max(
        0, a["bbox_pts"][1] - b["bbox_pts"][3], b["bbox_pts"][1] - a["bbox_pts"][3]
    )


def _nearest_caption(
    e: dict, captions: list[dict], order: dict[str, int]
) -> dict | None:
    same_page = [c for c in captions if c["page_number"] == e["page_number"]]
    return min(
        same_page,
        key=lambda c: abs(order[c["element_id"]] - order[e["element_id"]]),
        default=None,
    )


def content_hash(d: ChunkDraft) -> str:
    shas = ",".join(sorted(a["sha256"] for a in d.asset_refs))
    text = f"{d.original_text}\x1f{d.table_html or ''}\x1f{shas}"
    return hashlib.sha256(text.encode()).hexdigest()


def chunk_id(run_id: str, params_hash: str, ordinal: int, content_hash: str) -> str:
    """Run-scoped and deterministic, like storage.artifact_id."""
    key = f"{run_id}|{params_hash}|{ordinal}|{content_hash}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, key))


def build_chunks(
    elements: list[dict], assets: dict[str, dict], chunking: dict, visual: dict
) -> list[ChunkDraft]:
    """Chunks for one document version. `assets` maps artifact id to {kind, sha256}.

    Tables end a text segment and are chunks of their own; visuals are attached to a text chunk
    or stand alone; empty elements become skipped chunks. Every element lands in some chunk.
    """
    order = {e["element_id"]: i for i, e in enumerate(elements)}
    by_id = {e["element_id"]: e for e in elements}
    kinds = {i: _kind(e) for i, e in by_id.items()}
    paths = section_paths(elements)
    policy = visual["policy"]
    atomic = lambda e: _draft(e["text"], [SourceRef(element_id=e["element_id"])], by_id)
    captions = [
        e
        for e in elements
        if kinds[e["element_id"]] == "flow"
        and (
            e["category"] in {"Caption", "FigureCaption"}
            or _CAPTION.match(e["text"].strip())
        )
    ]

    segments = [[]]
    for e in elements:
        if kinds[e["element_id"]] == "flow":
            segments[-1].append(e)
        elif kinds[e["element_id"]] == "table":
            segments.append([])
    flow, chunks = [], []  # chunks: (element order, draft)
    for seg in segments:
        key = 0
        for d in STRATEGIES[chunking["strategy"]](seg, chunking) if seg else []:
            if d.source_elements:  # a token window inside a blank-line gap has none
                key = order[d.source_elements[0].element_id]
            flow.append(d)
            chunks.append((key, d))
    placed = set()
    for d in flow:
        for r in d.source_elements:
            if r.element_id not in placed:
                placed.add(r.element_id)
                d.asset_refs += _assets(by_id[r.element_id], assets, "own")
        if not d.original_text.strip() and not d.asset_refs:
            d.status, d.skip_reason = "skipped", "empty"
    for e in elements:
        eid = e["element_id"]
        if kinds[eid] == "table":
            d = atomic(e)
            d.table_html, d.asset_refs = e["text_as_html"], _assets(e, assets, "own")
            cap = _nearest_caption(e, captions, order) if policy != "none" else None
            d.association = [
                _note(
                    eid,
                    "table_standalone",
                    policy,
                    [cap["element_id"]] if cap else [],
                    "table kept whole",
                )
            ]
            chunks.append((order[eid], d))
        elif kinds[eid] == "empty":
            d = atomic(e)
            d.status, d.skip_reason = "skipped", "empty"
            chunks.append((order[eid], d))
    chunks.sort(key=lambda c: c[0])  # stable: ties keep creation order
    section = lambda d: (
        paths[d.source_elements[0].element_id] if d.source_elements else []
    )
    text_chunks = [d for d in flow if d.status == "ok"]
    chunk_of = {}
    for d in text_chunks:
        for r in d.source_elements:
            chunk_of.setdefault(r.element_id, d)

    for e in elements:
        eid = e["element_id"]
        if kinds[eid] != "visual":
            continue
        target, method, anchor, reason = None, "standalone", [], "policy none"
        if policy == "section_proximity" and e["asset_ids"]:
            cap = _nearest_caption(e, captions, order)
            same = [d for d in text_chunks if section(d) == paths[eid]]
            refs = [
                (i, r.element_id)
                for i, d in enumerate(same)
                for r in d.source_elements
                if kinds[r.element_id] == "flow"
            ]
            on_page = [
                (g, i, o) for i, o in refs if (g := _gap(e, by_id[o])) is not None
            ]
            by_distance = [(abs(order[o] - order[eid]), i, o) for i, o in refs]
            reason = "no text chunk in the section"
            if cap:
                target, method, anchor, reason = (
                    chunk_of[cap["element_id"]],
                    "caption",
                    [cap["element_id"]],
                    "nearest caption",
                )
            elif on_page:
                _, i, o = min(on_page)
                target, method, anchor, reason = (
                    same[i],
                    "nearest_same_page",
                    [o],
                    "smallest gap on the page",
                )
            elif by_distance:
                _, i, o = min(by_distance)
                target, method, anchor, reason = (
                    same[i],
                    "nearest_in_section",
                    [o],
                    "nearest in the section",
                )
        note = _note(eid, method, policy, anchor, reason)
        if target is None:
            d = atomic(e)
            d.asset_refs, d.association = _assets(e, assets, "own"), [note]
            if not e["asset_ids"]:
                d.status, d.skip_reason = "skipped", "no_asset"
            chunks.append((order[eid], d))
            continue
        target.source_elements.append(SourceRef(element_id=eid))
        target.asset_refs += _assets(e, assets, "attached")
        target.association.append(note)
        fresh = _draft(target.original_text, target.source_elements, by_id)
        target.pages, target.page_start, target.page_end, target.bboxes = (
            fresh.pages,
            fresh.page_start,
            fresh.page_end,
            fresh.bboxes,
        )
    chunks.sort(key=lambda c: c[0])
    drafts = [d for _, d in chunks]
    for i, d in enumerate(drafts):
        d.section_path = section(d)
        d.section_title = d.section_path[-1] if d.section_path else None
        d.ordinal, d.strategy, d.content_hash = i, chunking["strategy"], content_hash(d)
    return drafts


def coverage(elements: list[dict], drafts: list[ChunkDraft]) -> dict:
    """Input versus output: ids of elements and assets that no chunk carries (must be empty)."""
    in_chunks = {r.element_id for d in drafts for r in d.source_elements}
    assets_in = {a["artifact_id"] for d in drafts for a in d.asset_refs}
    kinds = {e["element_id"]: _kind(e) for e in elements}
    dropped, visual_dropped = [], 0
    for e in elements:
        missing = [e["element_id"]] * (
            kinds[e["element_id"]] != "empty" and e["element_id"] not in in_chunks
        ) + [a for a in e["asset_ids"] if a not in assets_in]
        dropped += missing
        visual_dropped += bool(missing) and kinds[e["element_id"]] == "visual"
    notes = [
        n for d in drafts for n in d.association if n["method"] != "table_standalone"
    ]
    standalone = sum(n["method"] == "standalone" for n in notes)
    return {
        "visual_elements": {
            "total": sum(k == "visual" for k in kinds.values()),
            "associated": len(notes) - standalone,
            "standalone": standalone,
            "dropped": visual_dropped,
        },
        "table_chunks": sum(k == "table" for k in kinds.values()),
        "empty_elements": sum(k == "empty" for k in kinds.values()),
        "dropped_ids": dropped,
    }


def load_enriched(run_id: str) -> tuple[list[Artifact], Artifact, list[dict]]:
    """The run's artifacts, its `elements_enriched` artifact and that file's elements."""
    with session_scope() as session:
        artifacts = list(
            session.scalars(select(Artifact).where(Artifact.run_id == run_id))
        )
    source = next(a for a in artifacts if a.kind == "elements_enriched")
    return (
        artifacts,
        source,
        json.loads(safe_path(source.relative_path).read_bytes())["elements"],
    )


def source_ref(source: Artifact) -> dict:
    """The stage-result reference to the run's `elements_enriched` artifact."""
    return {
        "kind": source.kind,
        "path": source.relative_path,
        "sha256": source.sha256,
        "bytes": source.bytes,
        "artifact_id": source.id,
    }


def asset_map(artifacts: list[Artifact]) -> dict[str, dict]:
    """Artifact id to {kind, sha256} for the images, table crops and formula crops of a run."""
    return {
        a.id: {"kind": a.kind, "sha256": a.sha256}
        for a in artifacts
        if a.kind in ("image", "table_image", "formula_crop")
    }


def chunk_params(chunking: dict, visual: dict) -> dict:
    """The parameters and library versions a chunking run records, as the stage and the preview report them."""
    native = chunking["strategy"] in ("title", "basic")
    return {
        "effective_params": {
            **chunking,
            **({"include_orig_elements": True} if native else {}),
            "visual_association_policy": visual["policy"],
        },
        "library_versions": {
            name: version(name)
            for name in ("unstructured", "langchain-text-splitters", "tiktoken")
        },
    }


def chunk_stage(ctx: StageContext) -> StageResult:
    """Chunk the run's enriched elements and store the chunks in one transaction."""
    cfg = ctx.snapshot["config"]["effective"]
    chunking, visual = cfg["chunking"], cfg["visual_association"]
    artifacts, source, elements = load_enriched(ctx.run_id)
    drafts = build_chunks(elements, asset_map(artifacts), chunking, visual)
    report = coverage(elements, drafts)
    if report["dropped_ids"]:
        raise StageError(
            f"Chunking left out {len(report['dropped_ids'])} element or asset ids "
            f"(first: {report['dropped_ids'][:3]}), so no chunks were stored. "
            "This is a bug in the chunker: report it with the document and the chunking settings."
        )
    params = chunk_params(chunking, visual)
    params_hash = canonical_hash(
        {"chunking": chunking, "visual_association": visual, "partition": source.sha256}
    )
    now = datetime.now(UTC)
    rows = [
        Chunk(
            id=chunk_id(ctx.run_id, params_hash, d.ordinal, d.content_hash),
            run_id=ctx.run_id,
            document_version_id=ctx.document_version_id,
            status="skipped" if d.status == "skipped" else "chunked",
            params=params,
            created_at=now,
            **d.model_dump(exclude={"status", "source_elements"}),
            source_elements=[r.model_dump() for r in d.source_elements],
        )
        for d in drafts
    ]
    ctx.check_cancelled()

    def replace_rows(session) -> None:
        session.execute(delete(Chunk).where(Chunk.run_id == ctx.run_id))
        session.add_all(rows)

    ctx.write(replace_rows)
    notes = [n["method"] for d in drafts for n in d.association]
    return StageResult(
        counts={
            "strategy": chunking["strategy"],
            **params,
            **(
                {"tokenizer": chunking["tokenizer"]}
                if chunking["strategy"] == "count" and chunking["count_unit"] == "token"
                else {}
            ),
            "chunks": len(drafts),
            "skipped": sum(d.status == "skipped" for d in drafts),
            **{k: v for k, v in report.items() if k != "dropped_ids"},
            "association_methods": dict(Counter(notes)),
        },
        artifact_refs=[source_ref(source)],
    )


STAGE_MODALITY = {"image": "image", "table_image": "table", "formula_crop": "formula"}
MODALITY_ORDER = ("text", "image", "table", "formula")


def classify_chunk(
    source_element_ids: list[str],
    asset_refs: list[dict],
    skipped: bool,
    elements_by_id: dict[str, dict],
) -> tuple[list[str], bool, dict]:
    """Modalities of a chunk from its source elements and assets (flags only, no model, no text matching)."""
    if skipped:
        return [], False, {"modalities": [], "triggers": [], "uncertain": False}
    els = [elements_by_id[i] for i in source_element_ids]
    triggers = [
        {"element_id": e["element_id"], "modality": m}
        for e in els
        for m in ("image", "table", "formula")
        if e["modality"][m]
    ] + [
        {"artifact_id": a["artifact_id"], "modality": STAGE_MODALITY[a["kind"]]}
        for a in asset_refs
    ]
    found = {t["modality"] for t in triggers} | {
        "text" for e in els if e["modality"]["text"]
    }
    modalities = [m for m in MODALITY_ORDER if m in found]
    uncertain = any(e["uncertain"] for e in els) or any(
        e["modality"]["image"] and not e["asset_ids"] for e in els
    )
    info = {"modalities": modalities, "triggers": triggers, "uncertain": uncertain}
    return modalities, bool(found - {"text"}), info


def classify_stage(ctx: StageContext) -> StageResult:
    """Fill modalities, the summarization flag and the classification of the run's chunks."""
    _, source, elements = load_enriched(ctx.run_id)
    by_id = {e["element_id"]: e for e in elements}
    with session_scope() as session:
        chunks = list(session.scalars(select(Chunk).where(Chunk.run_id == ctx.run_id)))
    results = {
        c.id: classify_chunk(
            [r["element_id"] for r in c.source_elements],
            c.asset_refs,
            c.status == "skipped",
            by_id,
        )
        for c in chunks
    }
    ctx.check_cancelled()

    def save(session) -> None:
        for c in chunks:
            modalities, required, info = results[c.id]
            session.execute(
                update(Chunk)
                .where(Chunk.id == c.id)
                .values(
                    modalities=modalities,
                    summarization_required=required,
                    classification=info,
                    status="skipped" if c.status == "skipped" else "classified",
                )
            )

    ctx.write(save)
    live = [r for c in chunks if c.status != "skipped" for r in [results[c.id]]]
    return StageResult(
        counts={
            "classified": len(live),
            "skipped": len(chunks) - len(live),
            "summarization_required": sum(r[1] for r in live),
            "text_only": sum(not r[1] for r in live),
            "by_modality": dict(Counter(m for r in live for m in r[0])),
            "uncertain": sum(r[2]["uncertain"] for r in live),
        },
        artifact_refs=[source_ref(source)],
    )


STAGES.setdefault("chunk", chunk_stage)
STAGES.setdefault("classify", classify_stage)
