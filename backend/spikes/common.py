"""Shared helpers for the T01 spike scripts. Run them inside the worker container (see compose.spikes.yaml)."""

import importlib.metadata
import json
import os
import platform
import resource
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from unstructured.partition.pdf import partition_pdf
from unstructured.staging.base import elements_from_json, elements_to_json

ROOT = Path(os.environ.get("OPENRAG_ROOT") or Path(__file__).resolve().parents[2])
DATA = ROOT / "examples" / "data"
RESULTS = DATA / "spike-results"
PAPER = DATA / "attention-is-all-you-need.pdf"


def paper_path() -> Path:
    if not PAPER.exists():
        sys.exit(
            f"{PAPER} is missing: run `python3 examples/download_transformer_paper.py` on the host first"
        )
    return PAPER


def _rss_mib(who: int) -> float:
    # ru_maxrss is KiB on Linux and bytes on macOS.
    peak = resource.getrusage(who).ru_maxrss
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


@contextmanager
def measure():
    """Yields a dict filled on exit: wall seconds and peak RSS (MiB) of this process."""
    out: dict = {}
    start = time.perf_counter()
    try:
        yield out
    finally:
        out["wall_s"] = round(time.perf_counter() - start, 2)
        out["peak_rss_mib"] = _rss_mib(resource.RUSAGE_SELF)


def machine_line() -> dict:
    """The machine as seen from inside the container, plus what the host passed in (HOST_MACHINE, DOCKER_ENGINE)."""
    meminfo = dict(
        line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines()
    )
    limit = Path("/sys/fs/cgroup/memory.max")
    tools = {
        name: subprocess.run([name, flag], capture_output=True, text=True, check=True)
        for name, flag in (("tesseract", "--version"), ("pdftoppm", "-v"))
    }
    packages = (
        "unstructured",
        "unstructured-inference",
        "pymupdf",
        "opencv-python",
        "tiktoken",
        "langchain-text-splitters",
    )
    return {
        "host_as_given_by_host": os.environ.get("HOST_MACHINE"),
        "docker_engine_as_given_by_host": os.environ.get("DOCKER_ENGINE"),
        "container_arch": platform.machine(),
        "python": platform.python_version(),
        "cpus_visible": os.cpu_count(),
        "docker_vm_mem_gib": round(
            int(meminfo["MemTotal"].split()[0]) / 1024 / 1024, 2
        ),
        "container_mem_limit": limit.read_text().strip() if limit.exists() else None,
        "packages": {name: importlib.metadata.version(name) for name in packages},
        "tesseract": (
            tools["tesseract"].stdout or tools["tesseract"].stderr
        ).splitlines()[0],
        "poppler_pdftoppm": (
            tools["pdftoppm"].stdout or tools["pdftoppm"].stderr
        ).splitlines()[0],
    }


def write_result(sid: str, data: dict) -> None:
    data = {"sid": sid, "machine": machine_line(), **data}
    text = json.dumps(data, indent=2, default=str)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{sid}.json").write_text(text + "\n")
    print(text)


def partition_cache(dpi: int) -> Path:
    return DATA / f"partition-dpi{dpi}.json"


def hi_res_partition(
    path: Path, out_dir: Path, image_types=("Image", "Table"), dpi: int = 350
):
    """The one hi_res call all spikes use (the task-ticket S1 parameters); crops of image_types go to out_dir."""
    os.environ["PDF_RENDER_DPI"] = str(dpi)  # read by unstructured on each call
    out_dir.mkdir(parents=True, exist_ok=True)
    return partition_pdf(
        filename=str(path),
        strategy="hi_res",
        infer_table_structure=True,
        extract_image_block_types=list(image_types),
        extract_image_block_to_payload=False,
        extract_image_block_output_dir=str(out_dir),
        languages=["eng"],
    )


def cached_partition(dpi: int = 350):
    """The paper's partition at this PDF_RENDER_DPI: read from the cache, or computed once and cached."""
    cache = partition_cache(dpi)
    if not cache.exists():
        elements = hi_res_partition(
            paper_path(), DATA / f"partition-images-dpi{dpi}", dpi=dpi
        )
        elements_to_json(elements, filename=str(cache))
    return elements_from_json(filename=str(cache))


def iou(a, b) -> float:
    """Intersection over union of two pymupdf.Rect."""
    inter = (a & b).get_area()
    return inter / (a.get_area() + b.get_area() - inter) if inter > 0 else 0.0
