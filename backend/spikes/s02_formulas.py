"""S2: is "Formula" an accepted image-block type, which paper equations arrive as Formula, and a deterministic heuristic."""

import collections
import re
import traceback

from common import DATA, cached_partition, measure, paper_path, write_result

# Ground truth: display equations read off the PDF pages (author, by eye): (page, id, text fingerprint).
# The partition text is pdfminer/OCR text, so the fingerprint is a short stable substring.
GROUND_TRUTH = [
    (4, "eq1 attention (1)", "Attention(Q,K,V )"),
    (5, "multihead", "MultiHead(Q,K,V"),
    (5, "head_i", "where head"),
    (5, "eq2 FFN (2)", "FFN(x)"),
    (6, "PE sin", "PE(pos,2i)"),
    (6, "PE cos", "PE(pos,2i+1)"),
    (7, "eq3 lrate (3)", "lrate"),
]

TEXTLIKE = {"Formula", "NarrativeText", "UncategorizedText", "Title", "ListItem", "Header", "Footer", "FigureCaption"}
MATH_CHARS = set("=+-*/^_<>()[]{}|√∑∏∈≤≥·−×αβεσ⁢")
EQ_NUMBER = re.compile(r"\(\d{1,2}\)\s*$")


def features(el) -> dict:
    text = el.text.strip()
    pts = el.metadata.coordinates.points
    x0, x1 = pts[0][0], pts[2][0]
    page_w = el.metadata.coordinates.system.width
    words = re.findall(r"[A-Za-z]{4,}", text)
    return {
        "len": len(text),
        "symbol_density": sum(c in MATH_CHARS for c in text) / max(len(text), 1),
        "long_words": len(words),
        "has_eq_sign": "=" in text,
        "eq_number": bool(EQ_NUMBER.search(text)),
        "centered": abs((x0 + x1) / 2 - page_w / 2) < 0.08 * page_w,
        # Body text starts near 0.18 of the page width; display equations are indented. A numbered equation's box
        # runs to the right margin (the number is part of it), so it is not centered.
        "indented": x0 > 0.2 * page_w,
    }


def looks_like_display_equation(el) -> bool:
    """Short, indented line with '=' that either ends in an equation number or is centered with some math symbols."""
    f = features(el)
    if not (f["has_eq_sign"] and f["len"] <= 160 and f["indented"]):
        return False
    return f["eq_number"] or (f["centered"] and f["symbol_density"] >= 0.07 and f["long_words"] <= 4)


def classify_ground_truth(elements) -> list[dict]:
    out = []
    for page, name, fp in GROUND_TRUTH:
        hits = [e for e in elements if e.metadata.page_number == page and fp in e.text.replace("⁢", "")]
        out.append(
            {
                "equation": name,
                "page": page,
                "categories": [e.category for e in hits],
                "texts": [e.text[:80] for e in hits],
            }
        )
    return out


def heuristic_counts(elements) -> dict:
    flagged = [e for e in elements if e.category in TEXTLIKE and looks_like_display_equation(e)]
    covered, tp, fp = set(), [], []
    for e in flagged:
        hit = [name for page, name, fp_ in GROUND_TRUTH if page == e.metadata.page_number and fp_ in e.text]
        (tp if hit else fp).append({"page": e.metadata.page_number, "category": e.category, "text": e.text[:80]})
        covered.update(hit)
    fn = [name for _, name, _ in GROUND_TRUTH if name not in covered]
    return {
        "flagged": len(flagged),
        "tp_elements": tp,
        "fp_elements": fp,
        "fn_equations": fn,
        "TP": len(tp),
        "FP": len(fp),
        "FN": len(fn),
        "ground_truth_equations": len(GROUND_TRUTH),
        "equations_covered": len(covered),
    }


def main() -> None:
    elements = cached_partition()
    base = {
        "ground_truth": classify_ground_truth(elements),
        "formula_elements_in_cached_partition": [
            {"page": e.metadata.page_number, "text": e.text[:80]} for e in elements if e.category == "Formula"
        ],
        "heuristic": heuristic_counts(elements),
        "heuristic_all_candidate_categories": dict(
            collections.Counter(e.category for e in elements if looks_like_display_equation(e))
        ),
        "note": "n = 7 equations on one paper; the rule was written after reading this partition, so these counts are optimistic.",
    }

    from unstructured.partition.pdf import partition_pdf

    out_dir = DATA / "s02-images-formula"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        with measure() as m:
            els = partition_pdf(
                filename=str(paper_path()),
                strategy="hi_res",
                infer_table_structure=True,
                extract_image_block_types=["Image", "Table", "Formula"],
                extract_image_block_to_payload=False,
                extract_image_block_output_dir=str(out_dir),
                languages=["eng"],
            )
        formula_block = {
            "accepted": True,
            **m,
            "by_category": dict(collections.Counter(e.category for e in els)),
            "formula_image_path_in_metadata": [e.metadata.image_path for e in els if e.category == "Formula"],
            "crop_files": sorted(p.name for p in out_dir.iterdir()),
        }
    except Exception as e:
        formula_block = {
            "accepted": False,
            "error": f"{type(e).__name__}: {e}",
            "traceback_tail": traceback.format_exc()[-600:],
        }
    write_result("s02-formulas", {**base, "formula_in_extract_image_block_types": formula_block})


if __name__ == "__main__":
    main()
