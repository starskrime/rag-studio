"""S1: hi_res partition of the paper. One process per run, so peak RSS belongs to that run.

  python s01_partition.py DPI RUN    # DPI 350 (the default) or 200, RUN a label such as cold or warm
Also writes examples/data/partition-dpi<DPI>.json for S2-S4 (read by common.cached_partition).
"""

import collections
import os
import sys
from pathlib import Path

import cv2  # importing proves libgl1 is enough; a failure here is the answer
from common import (
    DATA,
    hi_res_partition,
    measure,
    paper_path,
    partition_cache,
    write_result,
)
from huggingface_hub import hf_hub_download
from unstructured.staging.base import elements_to_json

dpi, run = int(sys.argv[1]), sys.argv[2]
hf_home = Path(os.environ["HF_HOME"])
# The files unstructured 0.27.38 loads for hi_res (seen in /hf_cache after a first run). Fetching them first, in
# their own timed step, separates the download from the partition: on a warm cache the step costs about nothing.
MODEL_FILES = {
    "unstructuredio/yolo_x_layout": ["yolox_l0.05.onnx"],
    "microsoft/table-transformer-structure-recognition": [
        "model.safetensors",
        "config.json",
        "preprocessor_config.json",
    ],
}


def hf_bytes() -> int:
    return sum(
        p.stat().st_size
        for p in hf_home.rglob("*")
        if p.is_file() and not p.is_symlink()
    )


bytes_before = hf_bytes()
with measure() as download:
    model_sizes = {
        f"{repo}/{name}": Path(hf_hub_download(repo, name)).stat().st_size
        for repo, names in MODEL_FILES.items()
        for name in names
    }
bytes_after_download = hf_bytes()

out_dir = DATA / f"s01-images-dpi{dpi}-{run}"
with measure() as partition:
    elements = hi_res_partition(paper_path(), out_dir, dpi=dpi)
elements_to_json(elements, filename=str(partition_cache(dpi)))

crops = sorted(p.name for p in out_dir.iterdir())
write_result(
    f"s01-dpi{dpi}-{run}",
    {
        "pdf_render_dpi": dpi,
        "cv2": cv2.__version__,
        "model_download": {**download, "files_bytes": model_sizes},
        "partition": partition,
        "elements": len(elements),
        "pages": len({e.metadata.page_number for e in elements}),
        "by_category": dict(
            collections.Counter(e.category for e in elements).most_common()
        ),
        "image_crops": crops,
        "image_crops_by_type": dict(
            collections.Counter(name.split("-")[0] for name in crops)
        ),
        "hf_cache_bytes": {
            "before": bytes_before,
            "after_download": bytes_after_download,
            "after_partition": hf_bytes(),
        },
        "hf_repos": sorted(p.name for p in (hf_home / "hub").glob("models--*")),
    },
)
