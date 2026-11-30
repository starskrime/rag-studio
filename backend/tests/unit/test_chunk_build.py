import json

import pytest

from app.ingestion.chunk import ChunkDraft, build_chunks, chunk_id, coverage

BASE = {
    "max_characters": 300,
    "new_after_n_chars": 200,
    "combine_text_under_n_chars": 0,
    "multipage_sections": True,
    "overlap": 0,
    "target_count": 2,
    "tokenizer": "cl100k_base",
    "chunk_size": 200,
    "chunk_overlap": 20,
    "separators": ["\n\n", "\n", " ", ""],
    "keep_separator": True,
}
VISUAL = {"policy": "section_proximity"}
STRATEGY_PARAMS = [
    {"strategy": "title"},
    {"strategy": "basic"},
    {"strategy": "count", "count_unit": "element"},
    {"strategy": "count", "count_unit": "token"},
    {"strategy": "recursive"},
]


def el(i, text, category="NarrativeText", page=1, assets=(), **kw):
    modality = {
        "text": bool(text.strip()) and not assets,
        "image": category == "Image",
        "table": category == "Table",
        "formula": category == "Formula" or kw.pop("formula", False),
    }
    return {
        "element_id": f"e{i}",
        "category": category,
        "text": text,
        "page_number": page,
        "category_depth": None,
        "parent_id": None,
        "bbox_pts": [0.0, 100.0 * i, 50.0, 100.0 * i + 20],
        "char_offset": None,
        "text_as_html": kw.pop("html", None),
        "modality": modality,
        "asset_ids": list(assets),
        **kw,
    }


def assets_of(*ids):
    return {i: {"kind": "image", "sha256": f"sha-{i}"} for i in ids}


ELEMENTS = [
    el(0, "Intro", "Title"),
    el(1, ("First paragraph of the intro. " * 3).strip()),
    el(2, "", "Image", assets=["a_fig1"]),
    el(3, "Figure 1: the first diagram", "FigureCaption"),
    el(4, ("Second paragraph. " * 20).strip()),
    el(5, "", "Image", assets=["a_fig2"]),
    el(6, "Figure 2: a second diagram"),
    el(7, "x = y + 1 (1)", "Formula", assets=["a_f1"], formula=True),
    el(8, "", "Formula", assets=["a_f2"], formula=True),
    el(
        9,
        "Table 1 results",
        "Table",
        html="<table><tr><td>1</td></tr></table>",
        assets=["a_t1"],
    ),
    el(10, "   ", "UncategorizedText"),
    el(11, ("Closing remarks. " * 3).strip()),
]
ASSETS = assets_of("a_fig1", "a_fig2", "a_f1", "a_f2", "a_t1")


def build(elements=ELEMENTS, strategy=None, policy="section_proximity"):
    chunking = {**BASE, **(strategy or {"strategy": "count", "count_unit": "element"})}
    return build_chunks(elements, ASSETS, chunking, {"policy": policy})


@pytest.mark.parametrize("strategy", STRATEGY_PARAMS, ids=lambda s: str(s))
def test_every_strategy_keeps_all_text_and_visual_assets(strategy, byte_encoding):
    """Invariant 6: no non-empty text, visual element or asset is lost by any strategy."""
    drafts = build(strategy=strategy)
    seen = [r.element_id for d in drafts for r in d.source_elements]
    for e in ELEMENTS:
        if e["text"].strip() or e["asset_ids"]:
            assert e["element_id"] in seen
    for e in ELEMENTS:
        if e["asset_ids"] and not e["text"].strip() or e["modality"]["table"]:
            assert seen.count(e["element_id"]) == 1
    refs = [a["artifact_id"] for d in drafts for a in d.asset_refs]
    assert sorted(refs) == sorted(ASSETS)
    cov = coverage(ELEMENTS, drafts)
    assert cov["dropped_ids"] == [] and cov["visual_elements"]["dropped"] == 0
    by_id = {e["element_id"]: e["text"] for e in ELEMENTS}
    for d in drafts:
        if d.table_html is None and d.status == "ok":
            for r in d.source_elements:
                if r.char_start is not None:
                    assert (
                        by_id[r.element_id][r.char_start : r.char_end]
                        in d.original_text
                    )
        assert all(d.pages) and d.page_start == (d.pages[0] if d.pages else None)
    assert [d.ordinal for d in drafts] == list(range(len(drafts)))
    assert any(d.section_title == "Intro" for d in drafts)
    first = {d.source_elements[0].element_id: d for d in drafts if d.source_elements}
    assert first["e9"].section_path == first["e10"].section_path == ["Intro"]
    assert first["e9"].section_title == "Intro"
    assert all(len(d.asset_refs) < 4 for d in drafts)


def test_table_is_standalone_with_html_and_image():
    """A table becomes one atomic chunk with its html and own table image."""
    (t,) = [d for d in build() if d.table_html]
    assert [r.element_id for r in t.source_elements] == ["e9"]
    assert t.table_html == ELEMENTS[9]["text_as_html"]
    assert [(a["artifact_id"], a["role"]) for a in t.asset_refs] == [("a_t1", "own")]
    assert t.association[0]["method"] == "table_standalone"


def test_empty_element_gives_skipped_chunk():
    """An element with only whitespace becomes a skipped chunk with reason empty."""
    (s,) = [d for d in build() if d.status == "skipped"]
    assert s.skip_reason == "empty" and s.source_elements[0].element_id == "e10"
    assert coverage(ELEMENTS, build())["empty_elements"] == 1


def test_caption_rule_both_caption_forms():
    """A figure joins the chunk with its caption, typed FigureCaption or NarrativeText."""
    drafts = build(strategy={"strategy": "count", "count_unit": "element"})
    for fig, cap in (("e2", "e3"), ("e5", "e6")):
        (d,) = [d for d in drafts if fig in [r.element_id for r in d.source_elements]]
        assert cap in [r.element_id for r in d.source_elements]
        note = next(n for n in d.association if n["element_id"] == fig)
        assert note["method"] == "caption" and note["anchor_element_ids"] == [cap]
        assert note["policy"] == "section_proximity"


def test_nearest_same_page_by_box_gap():
    """Without a caption the visual joins the chunk whose box is nearest on its page."""
    els = [
        el(0, "Intro", "Title"),
        el(1, "far text " * 3),
        el(2, "near text " * 3),
        el(3, "", "Image", assets=["a_fig1"]),
    ]
    els[1]["bbox_pts"] = [0, 0, 50, 10]
    els[2]["bbox_pts"] = [0, 290, 50, 300]
    els[3]["bbox_pts"] = [0, 310, 50, 400]
    chunking = {**BASE, "strategy": "count", "count_unit": "element", "target_count": 1}
    drafts = build_chunks(els, ASSETS, chunking, VISUAL)
    d = next(d for d in drafts if "e3" in [r.element_id for r in d.source_elements])
    assert d.source_elements[0].element_id == "e2"
    assert d.association[0]["method"] == "nearest_same_page"


def test_section_fallback_without_boxes_or_pages():
    """DOCX-like input with no boxes picks the nearest element in the section."""
    els = [el(i, f"para {i} " * 5, page=None, bbox_pts=None) for i in range(3)]
    els.insert(0, el(9, "Sec", "Title", page=None, bbox_pts=None))
    els.append(el(4, "", "Image", page=None, assets=["a_fig1"], bbox_pts=None))
    chunking = {**BASE, "strategy": "count", "count_unit": "element", "target_count": 1}
    drafts = build_chunks(els, ASSETS, chunking, VISUAL)
    d = next(d for d in drafts if d.association)
    assert d.association[0]["method"] == "nearest_in_section"
    assert d.source_elements[0].element_id == "e2" and d.pages == []


def test_standalone_when_section_has_no_text_chunk():
    """A visual in a section without text becomes its own chunk."""
    els = [el(0, "Sec", "Title"), el(1, "", "Image", assets=["a_fig1"])]
    # the title is text, but belongs to the section: use a second section instead
    els = [
        el(0, "Alpha text " * 3),
        el(1, "Empty sec", "Title"),
        el(2, "", "Image", assets=["a_fig1"]),
    ]
    els[0]["category"] = "Title"
    drafts = build_chunks(
        els, ASSETS, {**BASE, "strategy": "count", "count_unit": "element"}, VISUAL
    )
    d = next(d for d in drafts if d.asset_refs)
    assert [r.element_id for r in d.source_elements] == ["e2"]
    assert d.association[0]["method"] == "standalone"
    assert coverage(els, drafts)["visual_elements"]["standalone"] == 1


def test_policy_none_keeps_every_visual_standalone():
    """Policy none never attaches: each visual is its own chunk, none in two chunks."""
    drafts = build(policy="none")
    own = [
        d
        for d in drafts
        if d.association and d.association[0]["method"] == "standalone"
    ]
    assert sorted(d.source_elements[0].element_id for d in own) == ["e2", "e5", "e8"]
    assert all(len(d.source_elements) == 1 for d in own)
    assert coverage(ELEMENTS, drafts)["visual_elements"]["standalone"] == 3


def test_flowing_formula_keeps_its_crop_with_its_text():
    """A formula with text stays in the flow and its crop travels in the same chunk."""
    d = next(d for d in build() if "e7" in [r.element_id for r in d.source_elements])
    assert (
        "a_f1" in [a["artifact_id"] for a in d.asset_refs]
        and "x = y + 1" in d.original_text
    )


def test_token_window_inside_a_gap_is_a_skipped_chunk(byte_encoding):
    """A token window made only of the blank-line gap is counted as empty, not lost."""
    els = [el(0, "a" * 4), el(1, "b" * 4)]
    chunking = {
        **BASE,
        "strategy": "count",
        "count_unit": "token",
        "target_count": 2,
        "overlap": 0,
    }
    drafts = build_chunks(els, {}, chunking, VISUAL)
    gap = [d for d in drafts if not d.source_elements]
    assert [(d.status, d.skip_reason) for d in gap] == [("skipped", "empty")]
    assert coverage(els, drafts)["dropped_ids"] == []


def test_coverage_reports_a_dropped_visual():
    """Removing a visual chunk makes coverage list the element and its asset."""
    drafts = [
        d
        for d in build(policy="none")
        if "e5" not in [r.element_id for r in d.source_elements]
    ]
    cov = coverage(ELEMENTS, drafts)
    assert set(cov["dropped_ids"]) == {"e5", "a_fig2"}
    assert cov["visual_elements"]["dropped"] == 1


def test_coverage_counts_a_dropped_text_element_that_visuals_miss():
    """A dropped text element is in dropped_ids although no visual is dropped (the preview reports it)."""
    drafts = [
        d for d in build() if "e11" not in [r.element_id for r in d.source_elements]
    ]
    cov = coverage(ELEMENTS, drafts)
    assert cov["dropped_ids"] == ["e11"] and cov["visual_elements"]["dropped"] == 0


def test_image_without_asset_or_text_is_a_counted_skipped_visual():
    """An image-flagged element with no asset and no text is a visual skipped as no_asset, never lost."""
    els = [*ELEMENTS, el(12, "", "Image")]
    drafts = build(els)
    (d,) = [d for d in drafts if d.source_elements[0].element_id == "e12"]
    assert (d.status, d.skip_reason) == ("skipped", "no_asset")
    cov = coverage(els, drafts)
    assert cov["dropped_ids"] == [] and cov["empty_elements"] == 1
    assert cov["visual_elements"]["total"] == 4


def test_chunk_ids_and_content_hash_are_deterministic():
    """Same inputs give the same id and hash; ordinal, run or asset sha change them."""
    a, b = build(), build()
    assert [d.content_hash for d in a] == [d.content_hash for d in b]
    h = a[0].content_hash
    assert chunk_id("r1", "p", 0, h) == chunk_id("r1", "p", 0, h)
    assert (
        len(
            {
                chunk_id("r1", "p", 0, h),
                chunk_id("r1", "p", 1, h),
                chunk_id("r2", "p", 0, h),
            }
        )
        == 3
    )
    changed = build_chunks(
        ELEMENTS,
        {**ASSETS, "a_t1": {"kind": "image", "sha256": "other"}},
        {**BASE, "strategy": "count", "count_unit": "element"},
        VISUAL,
    )
    t = next(d for d in a if d.table_html)
    assert t.content_hash != next(d for d in changed if d.table_html).content_hash


def test_draft_round_trips_through_model_and_json():
    """AC12: model dump and JSON keep source elements, assets, boxes and association equal."""
    for d in build():
        assert ChunkDraft.model_validate(d.model_dump()) == d
        back = json.loads(json.dumps(d.model_dump()))
        for f in ("source_elements", "asset_refs", "bboxes", "association"):
            assert back[f] == d.model_dump()[f]
