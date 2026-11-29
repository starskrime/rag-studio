"""S3: chunkers compared on the S1 partition, plus the token-mode overlap unit and add_start_index accuracy."""

import inspect
import statistics
from collections import Counter
from itertools import pairwise

import tiktoken
from common import cached_partition, measure, write_result
from langchain_text_splitters import RecursiveCharacterTextSplitter
from unstructured.chunking.basic import chunk_elements
from unstructured.chunking.title import chunk_by_title
from unstructured.documents.elements import (
    Element,
    Formula,
    Image,
    NarrativeText,
    Table,
)

ENCODINGS = {
    name: tiktoken.get_encoding(name) for name in ("cl100k_base", "o200k_base")
}
ATOMIC = (Table, Image)
SEP = "\n\n"  # the separator Unstructured puts between elements of a chunk


def chunk_by_element_count(
    elements: list[Element], n: int, overlap: int
) -> list[list[Element]]:
    """Groups of n consecutive elements, the last `overlap` of each repeated at the start of the next.

    Tables and images are atomic: each sits alone in its own group and is never used as overlap.
    """
    if not 0 <= overlap < n:
        raise ValueError(f"overlap must be in [0, n), got {overlap} with n={n}")
    groups: list[list[Element]] = []
    window: list[Element] = []
    fresh = (
        0  # elements in the window that are not overlap copied from the previous group
    )
    for el in elements:
        if isinstance(el, ATOMIC):
            if fresh:
                groups.append(window)
            groups.append([el])
            window, fresh = [], 0
            continue
        window.append(el)
        fresh += 1
        if len(window) == n:
            groups.append(window)
            window, fresh = window[n - overlap :], 0
    if fresh:
        groups.append(window)
    return groups


def size_stats(texts: list[str]) -> dict:
    sizes = {"chars": [len(t) for t in texts]}
    sizes |= {
        name: [len(enc.encode(t)) for t in texts] for name, enc in ENCODINGS.items()
    }
    return {
        "chunks": len(texts),
        **{
            k: {"min": min(v), "median": statistics.median(v), "max": max(v)}
            for k, v in sizes.items()
        },
    }


def unstructured_row(chunks: list[Element], source: list[Element]) -> dict:
    """Metrics for Unstructured chunk objects, read from their orig_elements."""
    origs = [c.metadata.orig_elements for c in chunks]
    covered = {o.id for group in origs for o in group}
    tables = [e for e in source if isinstance(e, Table)]
    # A table is atomic when some chunk consists of that table alone.
    atomic = sum(
        any({o.id for o in group} == {t.id} for group in origs) for t in tables
    )
    return {
        **size_stats([c.text for c in chunks]),
        "tables_atomic": f"{atomic}/{len(tables)}",
        "orig_elements_recoverable": all(origs),
        "orig_elements_with_coordinates": f"{sum(o.metadata.coordinates is not None for g in origs for o in g)}/{sum(map(len, origs))}",
        "dropped_by_category": dict(
            Counter(e.category for e in source if e.id not in covered)
        ),
        "chunk_types": dict(Counter(type(c).__name__ for c in chunks)),
        # Formula and Image are not atomic: count the chunks they sit in and chunks made only of them.
        **{
            f"{kind.__name__}_elements_chunks": {
                "elements": sum(isinstance(e, kind) for e in source),
                "chunks_containing": sum(
                    any(isinstance(o, kind) for o in g) for g in origs
                ),
                "chunks_made_only_of": sum(
                    all(isinstance(o, kind) for o in g) for g in origs
                ),
            }
            for kind in (Formula, Image)
        },
    }


def overlap_probe(elements: list[Element], **kwargs) -> dict:
    """Measure what `overlap=` means: the text shared by consecutive chunks, in chars and cl100k tokens."""
    chunks = chunk_elements(elements, **kwargs)
    # Overlap = the longest suffix of a chunk that is a prefix of the next one.
    shared = [
        next(
            (
                a.text[-k:]
                for k in range(min(len(a.text), len(b.text)), 0, -1)
                if b.text.startswith(a.text[-k:])
            ),
            "",
        )
        for a, b in pairwise(chunks)
    ]
    return {
        "kwargs": kwargs,
        "chunks": len(chunks),
        "shared_chars": {"min": min(map(len, shared)), "max": max(map(len, shared))},
        "shared_cl100k_tokens": {
            "min": min(len(ENCODINGS["cl100k_base"].encode(s)) for s in shared),
            "max": max(len(ENCODINGS["cl100k_base"].encode(s)) for s in shared),
        },
    }


def langchain_row(
    splitter: RecursiveCharacterTextSplitter, source_text: str, source: list[Element]
) -> dict:
    docs = splitter.create_documents([source_text])
    texts = [d.page_content for d in docs]
    starts = [d.metadata["start_index"] for d in docs]
    accurate = sum(
        source_text[s : s + len(t)] == t for s, t in zip(starts, texts, strict=True)
    )
    tables = [e.text for e in source if isinstance(e, Table)]
    return {
        **size_stats(texts),
        "tables_atomic": f"{sum(any(t in c for c in texts) for t in tables)}/{len(tables)}",
        "orig_elements_recoverable": False,
        "orig_elements_with_coordinates": "0/0",
        "dropped_by_category": dict(Counter(e.category for e in source if not e.text)),
        "start_index_exact": f"{accurate}/{len(docs)}",
        "start_index_minus_one": starts.count(-1),
    }


elements = cached_partition()
tables = [e for e in elements if isinstance(e, Table)]
source_text = SEP.join(e.text for e in elements if e.text)
narrative = [e for e in elements if isinstance(e, NarrativeText)]
rows: dict[str, dict] = {}

title_kwargs = {
    "max_characters": 4000,
    "new_after_n_chars": 3000,
    "combine_text_under_n_chars": 0,
    "multipage_sections": True,
    "include_orig_elements": True,
    "overlap": 0,
}
with measure() as timing:
    rows["a_chunk_by_title"] = unstructured_row(
        chunk_by_title(elements, **title_kwargs), elements
    ) | {"kwargs": title_kwargs}
    basic_kwargs = {"max_characters": 4000, "new_after_n_chars": 3000, "overlap": 0}
    rows["b_chunk_elements_basic"] = unstructured_row(
        chunk_elements(elements, **basic_kwargs), elements
    ) | {"kwargs": basic_kwargs}
    for enc in ENCODINGS:
        token_kwargs = {
            "max_tokens": 1000,
            "new_after_n_tokens": 750,
            "tokenizer": enc,
            "overlap": 0,
        }
        rows[f"c_chunk_elements_tokens_{enc}"] = unstructured_row(
            chunk_elements(elements, **token_kwargs), elements
        ) | {"kwargs": token_kwargs}
    rows["d_recursive_chars"] = langchain_row(
        RecursiveCharacterTextSplitter(
            chunk_size=4000, chunk_overlap=200, add_start_index=True
        ),
        source_text,
        elements,
    )
    rows["d_recursive_tiktoken_o200k"] = langchain_row(
        RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            encoding_name="o200k_base",
            chunk_size=1000,
            chunk_overlap=100,
            add_start_index=True,
        ),
        source_text,
        elements,
    )
    groups = chunk_by_element_count(elements, n=10, overlap=2)
    rows["e_element_count_n10_overlap2"] = {
        **size_stats([SEP.join(e.text for e in g) for g in groups]),
        "tables_atomic": f"{sum(g == [t] for t in tables for g in groups)}/{len(tables)}",
        "orig_elements_recoverable": True,
        "orig_elements_with_coordinates": f"{sum(e.metadata.coordinates is not None for g in groups for e in g)}/{sum(map(len, groups))}",
        "dropped_by_category": dict(
            Counter(e.category for e in elements if not any(e in g for g in groups))
        ),
    }

# Overlap unit: one long narrative stream cut by the oversized-text splitter; overlap_all adds the whole-element path.
one_long = [NarrativeText(text=" ".join(e.text for e in narrative))]
probes = {
    "chars_mode_split": overlap_probe(one_long, max_characters=400, overlap=50),
    "tokens_mode_split": overlap_probe(
        one_long, max_tokens=100, tokenizer="cl100k_base", overlap=20
    ),
    "chars_mode_overlap_all": overlap_probe(
        narrative,
        max_characters=600,
        new_after_n_chars=400,
        overlap=50,
        overlap_all=True,
    ),
    "tokens_mode_overlap_all": overlap_probe(
        narrative,
        max_tokens=150,
        new_after_n_tokens=100,
        tokenizer="cl100k_base",
        overlap=20,
        overlap_all=True,
    ),
}

write_result(
    "s03",
    {
        "timing": timing,
        "signatures": {
            "chunk_by_title": str(inspect.signature(chunk_by_title)),
            "chunk_elements": str(inspect.signature(chunk_elements)),
        },
        "source_text_chars": len(source_text),
        "table_chars": [len(t.text) for t in tables],
        "partition_elements": len(elements),
        "strategies": rows,
        "overlap_unit_probes": probes,
    },
)
