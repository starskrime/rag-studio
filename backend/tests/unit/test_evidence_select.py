import pytest

from app.retrieval.context import select_evidence


def chunk(text, h=None, assets=(), table=None):
    return {
        "original_text": text,
        "table_html": table,
        "content_hash": h or text,
        "document": {"id": "d", "filename": "a.pdf", "version_id": "v"},
        "section_path": [],
        "pages": [1],
        "assets": list(assets),
    }


def asset(aid, available=True):
    return {
        "asset_id": aid,
        "kind": "figure",
        "page": 1,
        "url": f"/a/{aid}",
        "path": f"p/{aid}",
        "mime": "image/png",
        "available": available,
    }


def cands(*dists):
    return [
        {"rank": i + 1, "chunk_id": f"c{i}", "distance": d, "dropped_reason": None}
        for i, d in enumerate(dists)
    ]


def run(chunks, dists=None, budget=1000, images=4):
    c = cands(*(dists or [0.1] * len(chunks)))
    return select_evidence(
        c,
        {f"c{i}": ch for i, ch in enumerate(chunks)},
        token_budget=budget,
        max_images=images,
    )


def test_threshold_is_inclusive_max_distance_and_kept_in_trace(byte_encoding):
    """A candidate pre-dropped above the threshold stays in the trace and is never refilled."""
    c = cands(0.5, 0.9, 0.5)
    c[1]["dropped_reason"] = "above_distance_threshold"
    sel = select_evidence(
        c, {f"c{i}": chunk(f"t{i}") for i in range(3)}, token_budget=100, max_images=0
    )
    assert [x["dropped_reason"] for x in sel.candidates] == [
        None,
        "above_distance_threshold",
        None,
    ]
    assert [i.source_id for i in sel.items] == ["S1", "S2"]
    assert sel.counts["after_threshold"] == 2 and sel.counts["candidates"] == 3


def test_duplicate_content_hash_keeps_better_rank(byte_encoding):
    """Equal content_hash drops the worse-ranked chunk as duplicate_content."""
    sel = run([chunk("aa", "h"), chunk("bb", "h"), chunk("cc")])
    assert [i.chunk_id for i in sel.items] == ["c0", "c2"]
    assert sel.candidates[1]["dropped_reason"] == "duplicate_content"
    assert sel.counts["after_dedupe"] == 2


def test_token_budget_skips_big_chunk_and_later_small_one_fits(byte_encoding):
    """A chunk over the budget is dropped, later smaller chunks may still fit, used stays within limit."""
    sel = run([chunk("a" * 5), chunk("b" * 50), chunk("c" * 5)], budget=12)
    assert [i.chunk_id for i in sel.items] == ["c0", "c2"]
    assert sel.candidates[1]["dropped_reason"] == "token_budget"
    assert sel.budgets["tokens"] == {"used": 10, "limit": 12, "estimated": True}


def test_single_chunk_larger_than_budget_gives_zero_sources(byte_encoding):
    """One chunk bigger than the whole budget is a valid empty result."""
    sel = run([chunk("a" * 50)], budget=10)
    assert sel.items == [] and sel.counts["selected"] == 0


def test_image_budget_keeps_text_and_records_dropped_image(byte_encoding):
    """Images past the budget go to images_dropped while the chunk text is kept."""
    sel = run([chunk("t", assets=[asset("x"), asset("y")])], images=1)
    item = sel.items[0]
    assert [a.asset_id for a in item.assets] == ["x"]
    assert item.images_dropped == [{"asset_id": "y", "reason": "image_budget"}]
    assert "1 image(s) omitted: image_budget" in item.sent_text
    assert sel.budgets["images"] == {"used": 1, "limit": 1}


def test_shared_asset_appears_once(byte_encoding):
    """A later source referencing an already shown asset records shared_asset_refs instead of repeating it."""
    sel = run([chunk("a", assets=[asset("x")]), chunk("b", assets=[asset("x")])])
    assert sel.items[1].assets == []
    assert sel.items[1].shared_asset_refs == [{"asset_id": "x", "source_id": "S1"}]
    assert sel.budgets["images"]["used"] == 1


def test_unavailable_asset_is_dropped_not_fatal(byte_encoding):
    """A missing asset is recorded as asset_unavailable and the chunk text survives."""
    sel = run([chunk("a", assets=[asset("x", available=False)])])
    assert sel.items[0].images_dropped == [
        {"asset_id": "x", "reason": "asset_unavailable"}
    ]


@pytest.mark.parametrize("sizes", [[3, 3, 3], [1, 40, 1, 40, 2], [40, 1]])
def test_selection_never_reorders_and_source_ids_follow_rank(byte_encoding, sizes):
    """Selected items keep candidate order and are numbered S1..Sn consecutively."""
    sel = run([chunk(str(i) + "x" * n) for i, n in enumerate(sizes)], budget=20)
    assert [i.rank for i in sel.items] == sorted(i.rank for i in sel.items)
    assert [i.source_id for i in sel.items] == [
        f"S{n + 1}" for n in range(len(sel.items))
    ]
