"""Check a seed dataset's ground truth against its PDF: sha256, schema, and every anchor's page, quote and bbox.

Usage: python scripts/verify_dataset.py <seed.json> <pdf>   (exit 0 only when everything holds)
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pymupdf

# a script's own folder is on sys.path, not backend/, where the app package lives
sys.path.insert(0, str(Path(__file__).parents[1]))

from app.evaluation.datasets import validate_cases


def verify(seed: dict, pdf: Path) -> tuple[list[str], str, str]:
    """Return (problems, sha256 of the pdf, arXiv stamp line of page 1)."""
    sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
    doc = pymupdf.open(pdf)
    stamp = next(
        (line for line in doc[0].get_text().splitlines() if "arXiv:" in line), ""
    )
    problems = []

    covered = [m for m in seed["source_manifest"] if m.get("filename") == pdf.name]
    if not covered:
        problems.append(f"manifest: no entry for {pdf.name}")
    problems += [
        f"manifest {m['filename']}: sha256 {m['document_sha256']} != pdf {sha}"
        for m in covered
        if m["document_sha256"].lower() != sha
    ]

    cases, _, issues = validate_cases(seed["cases"], seed["source_manifest"])
    problems += [
        f"{i.case_id or i.index}: {i.path} {i.code}: {i.message}" for i in issues
    ]

    for case in cases:
        for n, anchor in enumerate(case.evidence_anchors):
            label = f"{case.case_id} anchor {n}"
            if anchor.document_sha256 != sha or anchor.page is None:
                continue
            if anchor.page > len(doc):
                problems.append(f"{label}: page {anchor.page} beyond {len(doc)} pages")
                continue
            page = doc[anchor.page - 1]
            hits = page.search_for(anchor.quote) if anchor.quote else []
            if anchor.quote and not hits:
                problems.append(f"{label}: quote not found on page {anchor.page}")
            if anchor.bbox:
                box = pymupdf.Rect(*anchor.bbox.model_dump().values())
                if not page.rect.contains(box):
                    problems.append(f"{label}: bbox outside page {anchor.page}")
                elif hits and not any(box.intersects(h) for h in hits):
                    problems.append(f"{label}: bbox overlaps no located quote")
    return problems, sha, stamp


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("seed", type=Path)
    parser.add_argument("pdf", type=Path)
    args = parser.parse_args(argv)
    seed = json.loads(args.seed.read_text(encoding="utf-8"))
    problems, sha, stamp = verify(seed, args.pdf)
    print(f"arXiv stamp: {stamp}\nsha256: {sha}")
    for problem in problems:
        print(f"FAIL {problem}")
    print(f"{len(seed['cases'])} cases, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
