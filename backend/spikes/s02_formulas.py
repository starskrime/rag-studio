"""S2: is "Formula" an accepted image-block type, which paper equations arrive as Formula, and a deterministic heuristic."""

import collections
import re
from pathlib import Path

from common import (
    DATA,
    cached_partition,
    hi_res_partition,
    measure,
    paper_path,
    write_result,
)

# Ground truth: display equations read off the PDF pages by the author: (page, name, text fingerprint).
GROUND_TRUTH = [
    (4, "eq1 attention (1)", "Attention(Q,K,V )"),
    (5, "multihead", "MultiHead(Q,K,V"),
    (5, "head_i", "where head"),
    (5, "eq2 FFN (2)", "FFN(x)"),
    (6, "PE sin", "PE(pos,2i)"),
    (6, "PE cos", "PE(pos,2i+1)"),
    (7, "eq3 lrate (3)", "lrate"),
]
MATH_CHARS = set("=+-*/^_<>()[]{}|√∑∏∈≤≥·−×αβεσ")

elements = cached_partition()
by_equation = {
    name: [
        e for e in elements if e.metadata.page_number == page and fingerprint in e.text
    ]
    for page, name, fingerprint in GROUND_TRUTH
}

# Heuristic. A text-like element (not Table/Image) is a display equation when it has "=", is at most 160 characters,
# starts right of 0.2 of the page width (body text starts near 0.18; a numbered equation's box runs to the right
# margin, so it is not centered), and either ends in an equation number "(n)" or is centered with math-symbol
# density >= 0.07 and at most 4 words of 4+ letters.
flagged = []
for e in elements:
    if e.category in ("Image", "Table", "Footer", "Header", "PageNumber"):
        continue
    text, c = e.text.strip(), e.metadata.coordinates
    x0, x1, page_w = c.points[0][0], c.points[2][0], c.system.width
    density = sum(ch in MATH_CHARS for ch in text) / max(len(text), 1)
    numbered = re.search(r"\(\d{1,2}\)\s*$", text)
    centered = abs((x0 + x1) / 2 - page_w / 2) < 0.08 * page_w
    is_display = numbered or (
        centered and density >= 0.07 and len(re.findall(r"[A-Za-z]{4,}", text)) <= 4
    )
    if "=" in text and len(text) <= 160 and x0 > 0.2 * page_w and is_display:
        flagged.append(e)


def score(predicted: list) -> dict:
    """Element-level TP/FP (does the element contain a ground-truth equation) and equation-level FN."""
    hit = [any(e in hits for hits in by_equation.values()) for e in predicted]
    covered = {
        name for name, hits in by_equation.items() if any(h in predicted for h in hits)
    }
    return {
        "TP_elements": sum(hit),
        "FP_elements": len(hit) - sum(hit),
        "FN_equations": [name for _, name, _ in GROUND_TRUTH if name not in covered],
        "equations_covered": len(covered),
    }


native_formula = [e for e in elements if e.category == "Formula"]
out_dir = DATA / "s02-images-formula"
with measure() as timing:
    with_formula = hi_res_partition(
        paper_path(), out_dir, image_types=("Image", "Table", "Formula")
    )
formulas = [e for e in with_formula if e.category == "Formula"]

write_result(
    "s02-formulas",
    {
        "ground_truth_equations": len(GROUND_TRUTH),
        "ground_truth": {
            name: {
                "page": page,
                "categories": [h.category for h in by_equation[name]],
                "texts": [h.text[:80] for h in by_equation[name]],
            }
            for page, name, _ in GROUND_TRUTH
        },
        "native_formula_label": score(native_formula),
        "heuristic": {
            **score(flagged),
            "flagged": [
                {
                    "page": e.metadata.page_number,
                    "category": e.category,
                    "text": e.text[:80],
                }
                for e in flagged
            ],
        },
        "note": "n = 7 equations on one paper; the rule was written after reading this partition, so counts are optimistic.",
        "formula_in_extract_image_block_types": {
            **timing,
            "formula_elements": len(formulas),
            "formula_crops_exist": all(
                e.metadata.image_path and Path(e.metadata.image_path).exists()
                for e in formulas
            ),
            "formula_image_paths": [e.metadata.image_path for e in formulas],
            "by_category": dict(collections.Counter(e.category for e in with_formula)),
        },
    },
)
