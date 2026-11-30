"""S13: API checks for T09 chunking (docs/spike.md). Run in the worker: cd /repo/backend/spikes && python s13_chunking_apis.py. Never imported by app/."""

import importlib.metadata as md
import inspect
import json

import tiktoken
from common import RESULTS, cached_partition
from langchain_text_splitters import RecursiveCharacterTextSplitter
from unstructured.chunking.basic import chunk_elements
from unstructured.chunking.title import chunk_by_title
from unstructured.staging.base import elements_from_dicts, elements_to_dicts

els = cached_partition()
raw = elements_to_dicts(els)
out: dict = {
    "versions": {
        n: md.version(n)
        for n in ("unstructured", "langchain-text-splitters", "tiktoken")
    },
    "elements": len(els),
}

# 1. elements_from_dicts on the four fields only
slim = [
    {
        "type": d["type"],
        "element_id": d["element_id"],
        "text": d["text"],
        "metadata": {
            k: d["metadata"][k]
            for k in ("page_number", "category_depth", "parent_id")
            if k in d["metadata"]
        },
    }
    for d in raw
]
back = elements_from_dicts(slim)
chunks = chunk_by_title(
    back, max_characters=1000, new_after_n_chars=800, include_orig_elements=True
)
ids_in = {e.id for e in back}
ids_orig = {o.id for c in chunks for o in c.metadata.orig_elements}
out["elements_from_dicts"] = {
    "count_in": len(slim),
    "count_out": len(back),
    "ids_equal_input": [e.id for e in back] == [d["element_id"] for d in slim],
    "categories_equal": [e.category for e in back] == [e.category for e in els],
    "text_equal": [e.text for e in back] == [e.text for e in els],
    "page_number_kept": sum(e.metadata.page_number is not None for e in back),
    "parent_id_kept": sum(e.metadata.parent_id is not None for e in back),
    "category_depth_kept": sum(e.metadata.category_depth is not None for e in back),
    "orig_elements_ids_subset_of_input": ids_orig <= ids_in,
    "orig_elements_ids_cover_input": ids_orig == ids_in,
    "uncovered_by_category": sorted({e.category for e in back if e.id not in ids_orig}),
}
# element with a native-field dict that carries extra keys (image_path etc.) must also load
extra = [{**slim[0], "metadata": {**slim[0]["metadata"], "image_path": "x.jpg"}}]
out["elements_from_dicts"]["extra_metadata_key_accepted"] = (
    elements_from_dicts(extra)[0].metadata.image_path == "x.jpg"
)

# 2. keep_separator and add_start_index
stream = "\n\n".join(e.text for e in els if e.text)
res = {}
for ks in (True, False, "start", "end"):
    try:
        sp = RecursiveCharacterTextSplitter(
            chunk_size=1000, chunk_overlap=100, keep_separator=ks, add_start_index=True
        )
        docs = sp.create_documents([stream])
        exact = sum(
            stream[d.metadata["start_index"] :][: len(d.page_content)] == d.page_content
            for d in docs
        )
        res[str(ks)] = {
            "accepted": True,
            "stored_as": repr(sp._keep_separator),
            "chunks": len(docs),
            "start_index_exact": exact,
            "starts_with_separator": sum(d.page_content[:1] in "\n " for d in docs),
        }
    except Exception as e:  # noqa: BLE001 spike: record what is rejected
        res[str(ks)] = {"accepted": False, "error": f"{type(e).__name__}: {e}"}
out["keep_separator"] = res
out["default_separators"] = RecursiveCharacterTextSplitter()._separators

# 3. decode_with_offsets slice property
tok = {}
for name in ("cl100k_base", "o200k_base"):
    enc = tiktoken.get_encoding(name)
    ids = enc.encode(stream)
    text, offs = enc.decode_with_offsets(ids)
    ok = bad = 0
    mism: list = []
    for a in range(0, len(ids) - 100, 97):
        b = a + 100
        win = stream[offs[a] : offs[b]]
        ok += win == enc.decode(ids[a:b])
        if win != enc.decode(ids[a:b]):
            bad += 1
            mism.append(
                {
                    "window_start_token": a,
                    "slice": win[:30],
                    "decode": enc.decode(ids[a:b])[:30],
                    "has_replacement_char": "\ufffd" in enc.decode(ids[a:b]),
                }
            )
    tok[name] = {
        "tokens": len(ids),
        "decoded_equals_stream": text == stream,
        "offsets_len_equals_tokens": len(offs) == len(ids),
        "windows_equal": ok,
        "windows_different": bad,
        "stream_chars": len(stream),
        "mismatches": mism,
    }
out["decode_with_offsets"] = tok

# 4. overlap and table signatures
sizes = {}
cont = {}
for ov in (0, 50):
    ch = chunk_by_title(back, max_characters=500, new_after_n_chars=400, overlap=ov)
    sizes[ov] = [c.text for c in ch]
    # a continuation chunk starts inside the element the previous chunk ended in
    cont[ov] = [
        i > 0
        and c.metadata.orig_elements[0].id == ch[i - 1].metadata.orig_elements[-1].id
        for i, c in enumerate(ch)
    ]
out["title_overlap"] = {
    "chunks_overlap0": len(sizes[0]),
    "chunks_overlap50": len(sizes[50]),
    "texts_identical": sizes[0] == sizes[50],
    "chunks_differing": sum(a != b for a, b in zip(sizes[0], sizes[50], strict=True)),
    "differing_that_are_not_continuations": sum(
        a != b and not cont[50][i]
        for i, (a, b) in enumerate(zip(sizes[0], sizes[50], strict=True))
    ),
    "continuation_chunks": sum(cont[50]),
}
tabs = {}
for iso in (True, False):
    ch = chunk_by_title(
        back, max_characters=500, new_after_n_chars=400, isolate_table=iso
    )
    tabs[str(iso)] = {
        "chunks": len(ch),
        "types": sorted({type(c).__name__ for c in ch}),
        "chunks_with_table_and_other": sum(
            any(o.category == "Table" for o in c.metadata.orig_elements)
            and any(o.category != "Table" for o in c.metadata.orig_elements)
            for c in ch
        ),
    }
out["isolate_table"] = tabs
out["signatures"] = {
    "chunk_by_title": str(inspect.signature(chunk_by_title)),
    "chunk_elements": str(inspect.signature(chunk_elements)),
}
RESULTS.mkdir(parents=True, exist_ok=True)
(RESULTS / "s13.json").write_text(json.dumps(out, indent=2, default=str))
print(
    json.dumps({k: v for k, v in out.items() if k != "signatures"}, default=str)[:3000]
)
