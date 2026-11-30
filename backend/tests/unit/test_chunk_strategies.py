import pytest
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.ingestion.chunk import STRATEGIES, section_paths


def el(i, text, category="NarrativeText", page=1, depth=None, offset=None):
    return {
        "element_id": f"e{i}",
        "category": category,
        "text": text,
        "page_number": page,
        "category_depth": depth,
        "parent_id": None,
        "bbox_pts": [0.0, float(i), 10.0, float(i) + 1],
        "char_offset": offset,
    }


def texts_of(segment):
    return {e["element_id"]: e["text"] for e in segment}


def check_slices(segment, drafts):
    """Every draft's text is the whole-element join or one element's recorded slice."""
    by_id = texts_of(segment)
    for d in drafts:
        refs = d.source_elements
        assert all(r.offsets_verified for r in refs)
        parts = [by_id[r.element_id][r.char_start : r.char_end] for r in refs]
        assert d.original_text == "\n\n".join(parts) or (
            len(refs) == 1 and d.original_text == parts[0]
        )


PARAS = [
    el(i, f"Paragraph number {i} " + "word " * 8, page=1 + i // 3) for i in range(7)
]
DOC = [
    el(0, "Intro", "Title"),
    el(1, ("Alpha text. " * 5).strip()),
    el(2, "Methods", "Title"),
    el(3, ("Beta text. " * 5).strip()),
]


def count_params(unit="element", target=3, overlap=1):
    return {
        "count_unit": unit,
        "target_count": target,
        "overlap": overlap,
        "tokenizer": "cl100k_base",
    }


def test_count_element_windows_overlap_without_overlap_only_tail():
    """Element windows of 3 with overlap 1 over 7 elements are [0-2],[2-4],[4-6]."""
    drafts = STRATEGIES["count"](PARAS, count_params())
    ids = [[r.element_id for r in d.source_elements] for d in drafts]
    assert ids == [["e0", "e1", "e2"], ["e2", "e3", "e4"], ["e4", "e5", "e6"]]
    check_slices(PARAS, drafts)
    assert drafts[0].original_text == "\n\n".join(e["text"] for e in PARAS[:3])


def test_count_keeps_pages_and_bboxes_of_source_elements():
    """Each chunk lists the pages and element boxes of its source elements."""
    d = STRATEGIES["count"](PARAS, count_params())[1]
    assert d.pages == [1, 2] and (d.page_start, d.page_end) == (1, 2)
    assert [b["element_id"] for b in d.bboxes] == ["e2", "e3", "e4"]
    assert d.bboxes[0]["bbox_pts"] == PARAS[2]["bbox_pts"] and d.bboxes[0]["page"] == 1


def test_count_token_windows_slice_the_stream(byte_encoding):
    """Token windows are exact stream slices that cut elements and record split indexes."""
    seg = [el(0, "a" * 25), el(1, "b" * 25)]
    drafts = STRATEGIES["count"](seg, count_params("token", 20, 5))
    check_slices(seg, drafts)
    assert [len(d.original_text) for d in drafts] == [20, 20, 20, 7]
    ref = [r for d in drafts for r in d.source_elements if r.element_id == "e1"]
    assert [r.split_index for r in ref] == sorted({r.split_index for r in ref})
    assert len({r.split_index for r in ref}) == len(ref)


def test_recursive_offsets_verified_with_overlap():
    """Recursive chunks with overlap map to exact slices of the stream."""
    seg = [el(i, "Sentence one here. Sentence two there. " * 3) for i in range(3)]
    params = {
        "chunk_size": 60,
        "chunk_overlap": 20,
        "separators": ["\n\n", "\n", " ", ""],
        "keep_separator": True,
    }
    drafts = STRATEGIES["recursive"](seg, params)
    assert len(drafts) > 3
    check_slices(seg, drafts)


def test_recursive_falls_back_to_search_then_unverified(monkeypatch):
    """A wrong start_index is repaired by search; an absent text gets offsets_verified false."""
    seg = [el(0, "alpha beta gamma delta")]
    from langchain_core.documents import Document

    docs = [
        Document(page_content="beta gamma", metadata={"start_index": 0}),
        Document(page_content="not in the stream", metadata={"start_index": 3}),
    ]
    monkeypatch.setattr(
        RecursiveCharacterTextSplitter, "create_documents", lambda *a, **k: docs
    )
    params = {
        "chunk_size": 50,
        "chunk_overlap": 0,
        "separators": [" "],
        "keep_separator": True,
    }
    good, bad = STRATEGIES["recursive"](seg, params)
    ref = good.source_elements[0]
    assert (ref.char_start, ref.char_end, ref.offsets_verified) == (6, 16, True)
    ref = bad.source_elements[0]
    assert (ref.char_start, ref.char_end, ref.offsets_verified) == (None, None, False)
    assert bad.original_text == "not in the stream"


def test_title_never_merges_across_a_title():
    """With no merge threshold, title chunks start at each Title and keep the text unchanged."""
    params = {
        "max_characters": 500,
        "new_after_n_chars": 400,
        "overlap": 0,
        "combine_text_under_n_chars": 0,
        "multipage_sections": True,
    }
    drafts = STRATEGIES["title"](DOC, params)
    assert [[r.element_id for r in d.source_elements] for d in drafts] == [
        ["e0", "e1"],
        ["e2", "e3"],
    ]
    assert drafts[0].original_text == DOC[0]["text"] + "\n\n" + DOC[1]["text"]
    check_slices(DOC, drafts)


def test_basic_splits_oversized_element_with_verified_slices():
    """An oversized element splits into parts whose recorded slices equal the chunk text."""
    seg = [el(0, "word " * 100)]
    params = {"max_characters": 120, "new_after_n_chars": 100, "overlap": 0}
    drafts = STRATEGIES["basic"](seg, params)
    assert len(drafts) > 2
    assert [d.source_elements[0].split_index for d in drafts] == list(
        range(len(drafts))
    )
    for d in drafts:
        r = d.source_elements[0]
        assert r.offsets_verified
        assert (
            seg[0]["text"][r.char_start : r.char_end].strip() == d.original_text.strip()
        )


def test_doc_offsets_from_char_offset():
    """Non-PDF elements add their char_offset to the slice offsets."""
    seg = [el(0, "x" * 10, offset=[100, 110])]
    ref = STRATEGIES["count"](seg, count_params("element", 1, 0))[0].source_elements[0]
    assert (ref.doc_char_start, ref.doc_char_end) == (100, 110)


def test_section_paths_stack_by_depth():
    """Titles nest by category_depth, a missing depth is 0 and resets the path."""
    els = [
        el(0, "A", "Title", depth=0),
        el(1, "A1", "Title", depth=1),
        el(2, "body"),
        el(3, "B", "Title"),
        el(4, "tail"),
    ]
    paths = section_paths(els)
    assert paths["e2"] == ["A", "A1"] and paths["e4"] == ["B"]


@pytest.mark.parametrize("name", ["title", "basic", "count", "recursive"])
def test_empty_segment_gives_no_chunks(name):
    """An empty segment yields no drafts for every strategy."""
    params = {
        "title": {
            "max_characters": 500,
            "new_after_n_chars": 400,
            "overlap": 0,
            "combine_text_under_n_chars": 0,
            "multipage_sections": True,
        },
        "basic": {"max_characters": 500, "new_after_n_chars": 400, "overlap": 0},
        "count": count_params(),
        "recursive": {
            "chunk_size": 50,
            "chunk_overlap": 0,
            "separators": [" "],
            "keep_separator": True,
        },
    }[name]
    assert STRATEGIES[name]([], params) == []
