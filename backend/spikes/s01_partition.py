"""S1: hi_res partition of the paper. One process per run, so peak RSS belongs to that run.

python s01_partition.py LABEL [--dpi N] [--cache]
"""

import argparse
import collections
import os
import subprocess

from common import DATA, PARTITION_CACHE, measure, paper_path, write_result

HF_HOME = os.environ.get("HF_HOME", "/hf_cache")


def tree_bytes(path: str) -> int:
    out = subprocess.run(["du", "-sb", path], capture_output=True, text=True)
    return int(out.stdout.split()[0]) if out.returncode == 0 else 0


def hf_repos() -> dict:
    hub = os.path.join(HF_HOME, "hub")
    return {d: tree_bytes(os.path.join(hub, d)) for d in sorted(os.listdir(hub))} if os.path.isdir(hub) else {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--dpi", type=int)
    ap.add_argument("--cache", action="store_true", help="save the partition JSON for S2-S4")
    args = ap.parse_args()
    if args.dpi:
        os.environ["PDF_RENDER_DPI"] = str(args.dpi)

    try:
        import cv2

        cv2_note = f"import cv2 ok, {cv2.__version__}"
    except Exception as e:  # the answer to the libgl1 question is the error text
        cv2_note = f"import cv2 failed: {e!r}"

    before = {"hf": hf_repos(), "hf_bytes": tree_bytes(HF_HOME)}
    out_dir = DATA / f"s01-images-{args.label}"
    out_dir.mkdir(parents=True, exist_ok=True)

    from unstructured.partition.pdf import partition_pdf
    from unstructured.partition.utils.config import env_config
    from unstructured.staging.base import elements_to_json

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

    after = {"hf": hf_repos(), "hf_bytes": tree_bytes(HF_HOME)}
    counts = collections.Counter(e.category for e in elements)
    if args.cache:
        elements_to_json(elements, filename=str(PARTITION_CACHE))
    write_result(
        f"s01-{args.label}",
        {
            "pdf_render_dpi_effective": env_config.PDF_RENDER_DPI,
            "cv2": cv2_note,
            **m,
            "elements": len(elements),
            "pages": len({e.metadata.page_number for e in elements}),
            "by_category": dict(counts.most_common()),
            "image_crops_written": sorted(p.name for p in out_dir.iterdir()),
            "hf_cache_bytes_before": before["hf_bytes"],
            "hf_cache_bytes_after": after["hf_bytes"],
            "hf_repos_after": after["hf"],
            "partition_cached": args.cache,
        },
    )


if __name__ == "__main__":
    main()
