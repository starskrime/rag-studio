"""S1: hi_res partition of the paper. One process per run, so peak RSS belongs to that run.

  python s01_partition.py DPI RUN    # DPI 350 (the default) or 200, RUN a label such as cold or warm
Also writes examples/data/partition-dpi<DPI>.json for S2-S4.
"""

import collections
import os
import sys
from pathlib import Path

import cv2  # importing proves libgl1 is enough; a failure here is the answer
from common import DATA, measure, paper_path, write_result
from unstructured.partition.pdf import partition_pdf
from unstructured.staging.base import elements_to_json

dpi, run = sys.argv[1:3]
os.environ["PDF_RENDER_DPI"] = dpi  # read by unstructured on each call

hf_home = Path(os.environ["HF_HOME"])


def hf_bytes() -> int:
    return sum(p.stat().st_size for p in hf_home.rglob("*") if p.is_file() and not p.is_symlink())


bytes_before = hf_bytes()
out_dir = DATA / f"s01-images-dpi{dpi}"
out_dir.mkdir(parents=True, exist_ok=True)

with measure() as m:
    elements = partition_pdf(
        filename=str(paper_path()),
        strategy="hi_res",
        infer_table_structure=True,
        extract_image_block_types=["Image", "Table"],
        extract_image_block_to_payload=False,
        extract_image_block_output_dir=str(out_dir),
        languages=["eng"],
    )

elements_to_json(elements, filename=str(DATA / f"partition-dpi{dpi}.json"))
write_result(
    f"s01-dpi{dpi}-{run}",
    {
        "pdf_render_dpi": int(dpi),
        "cv2": cv2.__version__,
        **m,
        "elements": len(elements),
        "pages": len({e.metadata.page_number for e in elements}),
        "by_category": dict(collections.Counter(e.category for e in elements).most_common()),
        "image_crops": sorted(p.name for p in out_dir.iterdir()),
        "hf_cache_bytes_before": bytes_before,
        "hf_cache_bytes_after": hf_bytes(),
        "hf_repos": sorted(p.name for p in (hf_home / "hub").glob("models--*")),
    },
)
