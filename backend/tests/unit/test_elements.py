"""Unit tests for pure element enrichment: geometry, modality, formula heuristics, counts."""

import copy

import pytest

from app.ingestion.elements import bbox_pts, counts, enrich

PAGES = [{"page_number": 1, "width_pts": 612, "height_pts": 792, "rotation": 0}]
LAYOUT = {"layout_width": 612, "layout_height": 792, "system": "PixelSpace"}


def _el(category, text, box=(150, 300, 460, 330), **meta):
    """A raw element at `box` points on a 612 x 792 layout (scale 1.0)."""
    x0, y0, x1, y1 = box
    coords = {"points": [[x0, y0], [x0, y1], [x1, y1], [x1, y0]], **LAYOUT}
    return {
        "type": category,
        "element_id": f"id-{category}-{len(text)}",
        "text": text,
        "metadata": {"page_number": 1, "coordinates": coords, **meta},
    }


def _enrich_one(raw, heuristics=True):
    return enrich([raw], PAGES, "pdf", heuristics)[0]


def test_bbox_pts_matches_measured_paper_example():
    """The S4 Figure 1 box converts from 2975 x 3850 pixels to points within 0.1 pt."""
    points = [[955.5, 350.0], [955.5, 1917.3], [2019.5, 1917.3], [2019.5, 350.0]]
    got = bbox_pts(points, 2975, 3850, 612, 792)
    for g, w in zip(got, (196.6, 72.0, 415.4, 394.4), strict=True):
        assert g == pytest.approx(w, abs=0.1)


def test_enrich_preserves_raw_fields_and_does_not_mutate_input():
    """AC2: id, category, text, page, coordinates, hierarchy and table HTML survive; the input is untouched."""
    table = _el("Table", "a b", text_as_html="<table></table>", parent_id="p0")
    table["metadata"]["category_depth"] = 2
    raw = [_el("Title", "Intro"), table]
    before = copy.deepcopy(raw)
    out = enrich(raw, PAGES, "pdf", True)
    assert raw == before
    t = out[1]
    assert (t["element_id"], t["category"], t["text"], t["page_number"]) == (
        table["element_id"],
        "Table",
        "a b",
        1,
    )
    assert t["coordinates"] == table["metadata"]["coordinates"]
    assert (t["parent_id"], t["category_depth"]) == ("p0", 2)
    assert t["text_as_html"] == "<table></table>"
    assert t["order"] == 1
    assert t["modality"] == {
        "text": False,
        "image": False,
        "table": True,
        "formula": False,
    }
    assert "coordinates" not in t["metadata"] and "text_as_html" not in t["metadata"]
    assert out[0]["parent_id"] is None


def test_equation_shaped_text_is_heuristic_candidate_with_uncertainty():
    """AC5: a centered short display equation with a number is a heuristic-only candidate."""
    e = _enrich_one(
        _el("NarrativeText", "Attention(Q,K,V) = softmax(QK^T/sqrt(d_k))V (1)")
    )
    assert e["formula_candidate"]["method"] == "heuristic"
    assert "equation_number" in e["formula_candidate"]["signals"]
    assert e["modality"]["formula"] and not e["modality"]["text"]
    assert e["uncertain_reasons"] == ["heuristic_only_formula"]
    assert e["uncertain"] is True


@pytest.mark.parametrize(
    "raw",
    [
        _el(
            "NarrativeText",
            "We note that the value x = 3 is chosen because it makes the model converge quickly in every run we tried.",
        ),
        _el("ListItem", "y = x + 1 (2)"),
        _el("Title", "a = b + c (3)"),
        _el("NarrativeText", "(3)"),
    ],
)
def test_prose_list_title_and_bare_number_are_not_candidates(raw):
    """AC5: prose with an equals sign, a list item, a title and a lone equation number are not formulas."""
    assert _enrich_one(raw)["formula_candidate"] is None


def test_native_formula_with_empty_text_is_uncertain():
    """A native Formula is a candidate by itself; empty text marks it uncertain."""
    e = _enrich_one(_el("Formula", ""))
    assert e["formula_candidate"]["method"] == "native"
    assert e["uncertain_reasons"] == ["formula_text_empty"]


def test_heuristics_switch_off_keeps_only_native():
    """With the switch off only the native Formula category is a candidate."""
    eq = _el("NarrativeText", "Attention(Q,K,V) = softmax(QK^T/sqrt(d_k))V (1)")
    assert _enrich_one(eq, heuristics=False)["formula_candidate"] is None
    assert _enrich_one(_el("Formula", "E = mc^2"), heuristics=False)[
        "formula_candidate"
    ]


def test_garbled_text_and_out_of_page_box_are_flagged():
    """Replacement characters and a box outside the page add uncertainty reasons."""
    e = _enrich_one(_el("NarrativeText", "bad � text", box=(100, 780, 300, 900)))
    assert e["uncertain_reasons"] == ["formula_text_garbled", "bbox_out_of_page"]


def test_non_pdf_gets_char_offsets_and_no_geometry():
    """Non-PDF elements have no bbox; char_offset indexes the texts joined by a blank line."""
    raw = [
        {"type": "Title", "element_id": "a", "text": "Head", "metadata": {}},
        {"type": "NarrativeText", "element_id": "b", "text": "Body", "metadata": {}},
        {"type": "Image", "element_id": "c", "text": "", "metadata": {}},
    ]
    out = enrich(raw, [], "txt", True)
    assert [e["char_offset"] for e in out] == [[0, 4], [6, 10], None]
    assert all(e["bbox_pts"] is None and e["formula_candidate"] is None for e in out)
    assert out[2]["modality"]["image"] is True


def test_counts_summarise_enriched_elements():
    """counts reports elements, categories, pages, images, tables, formulas and uncertain."""
    out = enrich(
        [_el("Title", "T"), _el("Table", "x"), _el("Formula", "")], PAGES, "pdf", True
    )
    assert counts(out) == {
        "elements": 3,
        "by_category": {"Title": 1, "Table": 1, "Formula": 1},
        "pages": 1,
        "images": 0,
        "tables": 1,
        "formula_candidates": 1,
        "uncertain": 1,
    }
