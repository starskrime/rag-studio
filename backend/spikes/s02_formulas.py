"""S2: is "Formula" an accepted image-block type, which paper equations arrive as Formula, and a deterministic heuristic."""

import collections
import re

from common import DATA, cached_partition, measure, paper_path, write_result
from unstructured.partition.pdf import partition_pdf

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
page_of = {name: page for page, name, _ in GROUND_TRUTH}
by_equation = {
    name: [e for e in elements if e.metadata.page_number == page and fingerprint in e.text]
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
    if "=" in text and len(text) <= 160 and x0 > 0.2 * page_w:
        if numbered or (centered and density >= 0.07 and len(re.findall(r"[A-Za-z]{4,}", text)) <= 4):
            flagged.append(e)

covered = {name for name, hits in by_equation.items() if any(h in flagged for h in hits)}
tp = [e for e in flagged if any(e in hits for hits in by_equation.values())]
native = {name for name, hits in by_equation.items() if any(h.category == "Formula" for h in hits)}

out_dir = DATA / "s02-images-formula"
out_dir.mkdir(parents=True, exist_ok=True)
with measure() as m:
    with_formula = partition_pdf(  # a rejected type would raise here; the error text would be the finding
        filename=str(paper_path()),
        strategy="hi_res",
        infer_table_structure=True,
        extract_image_block_types=["Image", "Table", "Formula"],
        extract_image_block_to_payload=False,
        extract_image_block_output_dir=str(out_dir),
        languages=["eng"],
    )

write_result(
    "s02-formulas",
    {
        "ground_truth": {
            name: {
                "page": page_of[name],
                "categories": [h.category for h in hits],
                "texts": [h.text[:80] for h in hits],
            }
            for name, hits in by_equation.items()
        },
        "native_formula_covers": sorted(native),
        "heuristic": {
            "flagged": [{"page": e.metadata.page_number, "category": e.category, "text": e.text[:80]} for e in flagged],
            "TP_elements": len(tp),
            "FP_elements": len(flagged) - len(tp),
            "FN_equations": sorted(set(page_of) - covered),
            "equations_covered": len(covered),
            "ground_truth_equations": len(GROUND_TRUTH),
        },
        "note": "n = 7 equations on one paper; the rule was written after reading this partition, so counts are optimistic.",
        "formula_in_extract_image_block_types": {
            "accepted": True,
            **m,
            "by_category": dict(collections.Counter(e.category for e in with_formula)),
            "formula_image_paths": [e.metadata.image_path for e in with_formula if e.category == "Formula"],
        },
    },
)
