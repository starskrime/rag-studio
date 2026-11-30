"""Pure functions on Unstructured element dicts: points conversion, modality, formula heuristics, counts.

Formula heuristic (deterministic, thresholds are the constants below). A native `Formula` is
a candidate by itself. Any other element of FORMULA_CATEGORIES with a box is a candidate when
it has `=` or at least MATH_UNICODE_MIN math/Greek characters, looks like a short centered
display line, and ends with an equation number or has a high share of math symbols.
"""

import re
from collections import Counter

FORMULA_CATEGORIES = {"NarrativeText", "UncategorizedText", "Text"}
MATH_SYMBOLS = set("=+-*/^_<>|∑√−×≤≥∈")
MATH_DENSITY_MIN = 0.07
MATH_UNICODE_MIN = 2
DISPLAY_MAX_CHARS = 160
DISPLAY_MAX_WORDS = 4  # words of 4 or more letters
DISPLAY_MIN_LEFT = 0.2  # of the page width
DISPLAY_CENTER_TOLERANCE = 0.1  # of the page width
OUT_OF_PAGE_TOLERANCE_PTS = 1.0
_EQUATION_NUMBER = re.compile(r"\(\d{1,3}\)$")
_MATH_UNICODE = re.compile("[∀-⋿Ͱ-Ͽ]")
_WORD = re.compile(r"[^\W\d_]{4,}")


def bbox_pts(
    points: list[list[float]],
    layout_w: float,
    layout_h: float,
    page_w: float,
    page_h: float,
) -> list[float]:
    """Scale a layout-space polygon to [x0, y0, x1, y1] in unrotated, CropBox-relative points."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    sx, sy = page_w / layout_w, page_h / layout_h
    return [min(xs) * sx, min(ys) * sy, max(xs) * sx, max(ys) * sy]


def _heuristic_signals(
    category: str, text: str, bbox: list[float], page_w: float
) -> list[str]:
    stripped = text.strip()
    compact = re.sub(r"\s", "", stripped)
    math_chars = sum(c in MATH_SYMBOLS for c in compact)
    centre = (bbox[0] + bbox[2]) / 2
    checks = {
        "native_category": category == "Formula",
        "equation_number": bool(_EQUATION_NUMBER.search(stripped)),
        "math_density": bool(compact) and math_chars / len(compact) >= MATH_DENSITY_MIN,
        "math_unicode": len(_MATH_UNICODE.findall(stripped)) >= MATH_UNICODE_MIN,
        "short_display_line": len(stripped) <= DISPLAY_MAX_CHARS
        and len(_WORD.findall(stripped)) <= DISPLAY_MAX_WORDS
        and bbox[0] >= DISPLAY_MIN_LEFT * page_w
        and abs(centre - page_w / 2) <= DISPLAY_CENTER_TOLERANCE * page_w,
    }
    return [name for name, hit in checks.items() if hit]


def enrich(
    raw_elements: list[dict], pages: list[dict], fmt: str, formula_heuristics: bool
) -> list[dict]:
    """Derive the enriched element list from raw Unstructured dicts; the input is not modified."""
    sizes = {p["page_number"]: (p["width_pts"], p["height_pts"]) for p in pages}
    out, offset = [], 0
    for order, raw in enumerate(raw_elements):
        meta, category, text = raw["metadata"], raw["type"], raw.get("text") or ""
        coords = meta.get("coordinates")
        page_size = sizes.get(meta.get("page_number"))
        box = None
        if fmt == "pdf" and coords and page_size:
            box = bbox_pts(
                coords["points"],
                coords["layout_width"],
                coords["layout_height"],
                *page_size,
            )
        candidate = None
        if box and (
            category == "Formula"
            or (formula_heuristics and category in FORMULA_CATEGORIES)
        ):
            signals = _heuristic_signals(category, text, box, page_size[0])
            if category == "Formula":
                candidate = {"method": "native", "signals": signals}
            elif (
                ("=" in text or "math_unicode" in signals)
                and "short_display_line" in signals
                and ("equation_number" in signals or "math_density" in signals)
            ):
                candidate = {"method": "heuristic", "signals": signals}
        reasons = []
        if candidate and candidate["method"] == "heuristic":
            reasons.append("heuristic_only_formula")
        if category == "Formula" and not text.strip():
            reasons.append("formula_text_empty")
        if "�" in text or "(cid:" in text:
            reasons.append("formula_text_garbled")
        if box and (
            min(box[0], box[1]) < -OUT_OF_PAGE_TOLERANCE_PTS
            or box[2] > page_size[0] + OUT_OF_PAGE_TOLERANCE_PTS
            or box[3] > page_size[1] + OUT_OF_PAGE_TOLERANCE_PTS
        ):
            reasons.append("bbox_out_of_page")
        is_image, is_table = category in {"Image", "Picture"}, category == "Table"
        is_formula = candidate is not None
        char_offset = None
        if fmt != "pdf" and text:
            char_offset = [offset, offset + len(text)]
        offset += len(text) + 2  # "\n\n".join(texts)
        out.append(
            {
                "element_id": raw["element_id"],
                "order": order,
                "category": category,
                "text": text,
                "page_number": meta.get("page_number"),
                "parent_id": meta.get("parent_id"),
                "category_depth": meta.get("category_depth"),
                "text_as_html": meta.get("text_as_html"),
                "coordinates": coords if fmt == "pdf" else None,
                "bbox_pts": box,
                "char_offset": char_offset,
                "modality": {
                    "text": bool(text.strip())
                    and not (is_image or is_table or is_formula),
                    "image": is_image,
                    "table": is_table,
                    "formula": is_formula,
                },
                "asset_ids": [],
                "formula_candidate": candidate,
                "uncertain": bool(reasons),
                "uncertain_reasons": reasons,
                "metadata": {
                    k: v
                    for k, v in meta.items()
                    if k not in {"coordinates", "text_as_html", "image_path"}
                },
            }
        )
    return out


def counts(enriched: list[dict]) -> dict:
    """Totals shown in the run view; they come from the enriched file itself."""
    return {
        "elements": len(enriched),
        "by_category": dict(Counter(e["category"] for e in enriched)),
        "pages": len(
            {e["page_number"] for e in enriched if e["page_number"] is not None}
        ),
        "images": sum(e["modality"]["image"] for e in enriched),
        "tables": sum(e["modality"]["table"] for e in enriched),
        "formula_candidates": sum(e["formula_candidate"] is not None for e in enriched),
        "uncertain": sum(e["uncertain"] for e in enriched),
    }
