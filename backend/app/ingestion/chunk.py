"""Chunking strategies over one text segment: plain functions in a dict, each returning drafts with provenance.

A segment is a list of enriched element dicts (T08) that flow as text. Every draft keeps the source
element ids, pages and boxes; split parts record the slice of the element text they are, so
`element_text[char_start:char_end]` equals the chunk text, or `offsets_verified` is false.
"""

from collections import Counter

import tiktoken
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pydantic import BaseModel
from unstructured.chunking.basic import chunk_elements
from unstructured.chunking.title import chunk_by_title
from unstructured.staging.base import elements_from_dicts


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
