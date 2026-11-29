"""Shared helpers for the T01 spike scripts. Run them inside the worker container (see compose.spikes.yaml)."""

import json
import os
import resource
import sys
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(os.environ.get("OPENRAG_ROOT") or Path(__file__).resolve().parents[2])
DATA = ROOT / "examples" / "data"
RESULTS = DATA / "spike-results"
PAPER = DATA / "attention-is-all-you-need.pdf"


def paper_path() -> Path:
    if not PAPER.exists():
        sys.exit(f"{PAPER} is missing: run `python3 examples/download_transformer_paper.py` on the host first")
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
    meminfo = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    limit = Path("/sys/fs/cgroup/memory.max")
    return {
        "platform": sys.platform,
        "cpus_visible": os.cpu_count(),
        "docker_vm_mem_gib": round(int(meminfo["MemTotal"].split()[0]) / 1024 / 1024, 2),
        "container_mem_limit": limit.read_text().strip() if limit.exists() else None,
    }


def write_result(sid: str, data: dict) -> None:
    data = {"sid": sid, "machine": machine_line(), **data}
    text = json.dumps(data, indent=2, default=str)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{sid}.json").write_text(text + "\n")
    print(text)


def cached_partition(dpi: int = 350):
    """The element list S1 saved at this PDF_RENDER_DPI; S2-S4 read it instead of re-running hi_res."""
    from unstructured.staging.base import elements_from_json

    return elements_from_json(filename=str(DATA / f"partition-dpi{dpi}.json"))


def iou(a, b) -> float:
    """Intersection over union of two pymupdf.Rect."""
    inter = (a & b).get_area()
    return inter / (a.get_area() + b.get_area() - inter) if inter > 0 else 0.0
