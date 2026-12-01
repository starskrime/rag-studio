"""The `partition` stage: Unstructured in a child process, then raw and enriched JSON, crops and artifact rows.

Unstructured is imported only inside `partition_child`, so this module loads in the API image.
Everything is built under `runs/<run>/partition` and swapped into the final artifact
directory just before the rows are written (spec 4.3).
"""

import hashlib
import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime
from functools import partial
from importlib.metadata import version
from pathlib import Path

import pymupdf
from pydantic import SecretStr
from sqlalchemy import delete, update

from app.config import Settings, get_settings
from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.ingestion.elements import counts, enrich
from app.ingestion.pipeline import (
    STAGES,
    StageContext,
    StageError,
    StageResult,
    TransientStageError,
)
from app.ingestion.render import page_infos, render_clip
from app.models import Artifact, DocumentVersion, PartitionSample
from app.storage import (
    artifact_dir_rel,
    artifact_id,
    remove_tree,
    safe_path,
    sample_elements_file,
)
from app.validation import validate

log = logging.getLogger(__name__)
SAMPLE_PAGES = 2  # pages a setup sample partitions
POLL_S = 2  # how often a running child is checked for cancel and timeout
FORMATS = ("pdf", "docx", "html", "txt")
CROP_KINDS = {"Image": "image", "Table": "table_image"}


def partition_inputs(effective: dict) -> dict:
    """The config values a partition depends on; equal inputs mean a stored partition can be reused."""
    visual = effective["visual_association"]
    return {
        "partition": effective["partition"],
        **{
            k: visual[k]
            for k in (
                "crop_padding_pts",
                "formula_crop_dpi",
                "formula_heuristics_enabled",
            )
        },
    }


def partition_child(
    path: str, fmt: str, params: dict, out_dir: str, render_dpi: int
) -> None:
    """Run one Unstructured partitioner and write its elements and versions into `out_dir`."""
    os.environ["PDF_RENDER_DPI"] = str(render_dpi)  # read on each use, before any call
    from unstructured.partition.docx import partition_docx
    from unstructured.partition.html import partition_html
    from unstructured.partition.pdf import partition_pdf
    from unstructured.partition.text import partition_text
    from unstructured.staging.base import elements_to_dicts

    partitioners = {
        "pdf": partition_pdf,
        "docx": partition_docx,
        "html": partition_html,
        "txt": partition_text,
    }
    out = Path(out_dir)
    info = {
        "unstructured": version("unstructured"),
        "unstructured_inference": version("unstructured-inference"),
        "python": sys.version.split()[0],
    }
    try:
        elements = partitioners[fmt](filename=path, **params)
    except Exception as exc:
        info["error"] = type(
            exc
        ).__name__  # the message can hold paths; only the class crosses over
        (out / "child.json").write_text(json.dumps(info))
        raise
    (out / "elements_raw_unstructured.json").write_text(
        json.dumps(elements_to_dicts(elements))
    )
    (out / "child.json").write_text(json.dumps(info))


def run_child(check_cancelled: Callable[[], None], spec: dict) -> None:
    """Run `partition_child` as a subprocess (multiprocessing cannot spawn from a Celery child, spike S12)."""
    missing = [b for b in ("pdftoppm", "tesseract") if not shutil.which(b)]
    if missing and spec["fmt"] == "pdf" and spec["params"]["strategy"] != "fast":
        raise StageError(
            f"{' and '.join(missing)} not found in the worker image. "
            "Rebuild it with `docker compose build worker`."
        )
    timeout = get_settings().partition_timeout_s
    secrets = {
        n.upper() for n, f in Settings.model_fields.items() if f.annotation is SecretStr
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "app.ingestion.partition", json.dumps(spec)],
        env={k: v for k, v in os.environ.items() if k not in secrets},
        start_new_session=True,  # own process group, so the kill below reaches pdftoppm and tesseract
    )
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                proc.wait(timeout=POLL_S)
                break
            except subprocess.TimeoutExpired:
                check_cancelled()
                if time.monotonic() > deadline:
                    raise StageError(
                        f"Partitioning ran longer than {timeout} s and was stopped. "
                        "Raise PARTITION_TIMEOUT_S or upload a smaller document."
                    ) from None
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
    if proc.returncode < 0:
        raise StageError(
            f"The partition process was killed (signal {-proc.returncode}), usually "
            "for lack of memory. Give the worker more memory or upload a smaller document."
        )
    if proc.returncode:
        record = Path(spec["out_dir"]) / "child.json"
        error = json.loads(record.read_text()).get("error") if record.exists() else None
        if error == "LocalEntryNotFoundError":
            raise TransientStageError(
                "Could not load the layout model from the Hugging Face hub or the cache. "
                "Check network access and the HF_HOME cache volume, then retry the run."
            )
        raise StageError(
            f"The partition process failed ({error or f'exit code {proc.returncode}'}). "
            "The worker log has the error; fix it and retry the run."
        )


def _store(
    build: Path,
    rel: str,
    run_id: str,
    kind: str,
    key: str,
    name: str,
    data: bytes,
    **fields,
) -> dict:
    """Write `data` atomically into `build`; return the artifact row fields (`{sha8}` in `name` is filled)."""
    sha = hashlib.sha256(data).hexdigest()
    name = name.format(sha8=sha[:8])
    part = build / f"{name}.part"
    part.write_bytes(data)
    os.replace(part, build / name)
    return {
        "width_px": None,
        "height_px": None,
        "page_number": None,
        "element_id": None,
        "bbox_pts": None,
        "id": artifact_id(run_id, kind, key, sha),
        "kind": kind,
        "relative_path": f"{rel}/{name}",
        "sha256": sha,
        "bytes": len(data),
        **fields,
    }


def _flag(element: dict, reason: str) -> None:
    if reason not in element["uncertain_reasons"]:
        element["uncertain_reasons"].append(reason)
    element["uncertain"] = True


def enriched_elements(
    raw: list[dict], doc: pymupdf.Document | None, fmt: str, heuristics: bool
) -> tuple[list[dict], list[dict]]:
    """The page infos (with the layout size Unstructured used) and the enriched elements of a raw partition."""
    pages = page_infos(doc) if fmt == "pdf" else []
    layouts = {
        e["metadata"]["page_number"]: e["metadata"]["coordinates"]
        for e in reversed(raw)
        if e["metadata"].get("coordinates")
    }
    for page in pages:
        c = layouts.get(page["page_number"])
        page["layout_width"] = c["layout_width"] if c else None
        page["layout_height"] = c["layout_height"] if c else None
    return pages, enrich(raw, pages, fmt, heuristics)


def pdf_params(part: dict, crops: Path) -> dict:
    """The `partition_pdf` keyword arguments of a partition config; DOCX, HTML and TXT take none (spike S12)."""
    return {
        "strategy": part["strategy"],
        "infer_table_structure": part["infer_table_structure"],
        "extract_image_block_types": part["extract_image_block_types"],
        "languages": part["languages"],
        "hi_res_model_name": part["hi_res_model_name"],
        "extract_image_block_output_dir": str(crops),
    }


def partition_stage(ctx: StageContext) -> StageResult:
    """Partition one PDF, derive the enriched elements, store crops and register the artifacts."""
    cfg = ctx.snapshot["config"]["effective"]
    part, visual = cfg["partition"], cfg["visual_association"]
    with session_scope() as session:
        document = session.get(DocumentVersion, ctx.document_version_id).document
        fmt, file_path, kb_id, document_id = (
            document.format,
            document.file_path,
            document.knowledge_base_id,
            document.id,
        )
    if fmt not in FORMATS:
        raise StageError(
            f"The document format '{fmt}' cannot be partitioned. "
            f"Upload a PDF, DOCX, HTML or TXT file ({', '.join(FORMATS)})."
        )
    try:
        validate(safe_path(file_path), fmt)
    except ApiError as exc:
        raise StageError(f"{exc.message}. Upload a valid copy.") from None
    work = ctx.artifact_dir
    crops = work / "unstructured_crops"
    raw_file = work / "elements_raw_unstructured.json"
    ctx.check_cancelled()
    reusable = raw_file.exists() and ctx.checkpoint == {
        "phase": "partitioned",
        "raw_sha256": hashlib.sha256(raw_file.read_bytes()).hexdigest(),
    }
    pdf = fmt == "pdf"
    params = pdf_params(part, crops) if pdf else {}
    if not reusable:
        ctx.check_cancelled()  # a superseded attempt must not delete the shared work dir
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        run_child(
            ctx.check_cancelled,
            {
                "path": str(safe_path(file_path)),
                "fmt": fmt,
                "params": params,
                "out_dir": str(work),
                "render_dpi": part["render_dpi"],
            },
        )
        ctx.check_cancelled()
        ctx.save_checkpoint(
            {
                "phase": "partitioned",
                "raw_sha256": hashlib.sha256(raw_file.read_bytes()).hexdigest(),
            }
        )
    raw = json.loads(raw_file.read_text())
    child = json.loads((work / "child.json").read_text())
    ctx.emit(
        "partition.phase",
        {"stage": "partition", "phase": "partitioned", "elements": len(raw)},
    )

    rel = artifact_dir_rel(kb_id, document_id, ctx.document_version_id, ctx.run_id)
    build = work / "build"
    shutil.rmtree(build, ignore_errors=True)
    build.mkdir()
    store = partial(_store, build, rel, ctx.run_id)
    with pymupdf.open(safe_path(file_path)) if pdf else nullcontext() as doc:
        pages, enriched = enriched_elements(
            raw, doc, fmt, visual["formula_heuristics_enabled"]
        )
        wrapper = {
            "schema_version": 1,
            "partitioner": {
                **child,
                "strategy": part["strategy"],
                "format": fmt,
                "params": {**params, "render_dpi": part["render_dpi"]}
                if pdf
                else params,
            },
            "pages": pages,
            "elements": raw,
        }
        rows = [
            store(
                "raw_partition_json",
                "elements_raw.json",
                "elements_raw.json",
                json.dumps(wrapper, ensure_ascii=False).encode(),
                mime="application/json",
                provenance={"source": "unstructured", "format": fmt},
            )
        ]
        for element in enriched:
            fields = {
                "page_number": element["page_number"],
                "element_id": element["element_id"],
                "bbox_pts": element["bbox_pts"],
            }
            order, category = element["order"], element["category"]
            if (
                pdf
                and category in CROP_KINDS
                and category in part["extract_image_block_types"]
            ):
                image_path = raw[order]["metadata"].get("image_path")
                src = Path(image_path).resolve() if image_path else None
                if src and not src.is_relative_to(crops.resolve()):
                    raise StageError(
                        "Unstructured wrote a crop outside its output folder, so it was not used. "
                        "Retry the run; if it repeats, report the Unstructured version."
                    )
                if src is None or not src.is_file():
                    _flag(element, "image_crop_missing")
                else:
                    data = src.read_bytes()
                    pix = pymupdf.Pixmap(data)
                    rows.append(
                        store(
                            CROP_KINDS[category],
                            str(order),
                            f"el_{order}_{{sha8}}.jpg",
                            data,
                            mime="image/jpeg",
                            width_px=pix.width,
                            height_px=pix.height,
                            provenance={"source": "unstructured_crop"},
                            **fields,
                        )
                    )
                    element["asset_ids"].append(rows[-1]["id"])
            if element["modality"]["formula"]:
                clip = render_clip(
                    doc[element["page_number"] - 1],
                    element["bbox_pts"],
                    visual["crop_padding_pts"],
                    visual["formula_crop_dpi"],
                    get_settings().max_crop_pixels,
                )
                if clip is None:
                    _flag(element, "bbox_out_of_page")
                else:
                    png, width, height, render = clip
                    rows.append(
                        store(
                            "formula_crop",
                            str(order),
                            f"el_{order}_{{sha8}}.png",
                            png,
                            mime="image/png",
                            width_px=width,
                            height_px=height,
                            provenance={"source": "pymupdf_clip", **render},
                            **fields,
                        )
                    )
                    element["asset_ids"].append(rows[-1]["id"])
    rows.append(
        store(
            "elements_enriched",
            "elements.json",
            "elements.json",
            json.dumps(
                {"schema_version": 1, "pages": pages, "elements": enriched},
                ensure_ascii=False,
            ).encode(),
            mime="application/json",
            provenance={"source": "derived", "format": fmt},
        )
    )
    ctx.emit(
        "partition.phase",
        {"stage": "partition", "phase": "assets_extracted", "elements": len(enriched)},
    )

    ctx.check_cancelled()
    final, old = safe_path(rel), safe_path(rel + ".old")
    shutil.rmtree(old, ignore_errors=True)
    final.parent.mkdir(parents=True, exist_ok=True)
    if final.exists():
        os.replace(final, old)
    os.replace(build, final)
    now = datetime.now(UTC)

    def replace_rows(session) -> None:
        session.execute(delete(Artifact).where(Artifact.run_id == ctx.run_id))
        session.add_all(
            Artifact(
                run_id=ctx.run_id,
                document_version_id=ctx.document_version_id,
                created_at=now,
                **row,
            )
            for row in rows
        )

    ctx.write(replace_rows)
    remove_tree(work)
    shutil.rmtree(old, ignore_errors=True)
    return StageResult(
        counts=counts(enriched),
        artifact_refs=[
            {
                "kind": r["kind"],
                "path": r["relative_path"],
                "sha256": r["sha256"],
                "bytes": r["bytes"],
                "artifact_id": r["id"],
            }
            for r in rows
        ],
    )


def sample_partition(sample_id: str) -> None:
    """Partition the first `SAMPLE_PAGES` pages of a document for a `PartitionSample` row and store the enriched elements.

    A real Unstructured run with the row's settings, minus image crops (spec 4(c)); it is not a pipeline run.
    A failure is recorded on the row, never raised, so the setup screen can show it.
    """
    with session_scope() as session:
        sample = session.get(PartitionSample, sample_id)
        if sample is None:
            return  # the document was deleted before the task ran
        version = session.get(DocumentVersion, sample.document_version_id)
        settings = sample.settings
        fmt, file_path = version.document.format, version.document.file_path
        target = sample_elements_file(version, sample.inputs_hash)
    part, pdf = settings["partition"], fmt == "pdf"
    try:
        with (
            tempfile.TemporaryDirectory() as tmp,
            pymupdf.open(safe_path(file_path)) if pdf else nullcontext() as doc,
        ):
            path, page_count = safe_path(file_path), None
            if pdf:
                page_count = len(doc)
                doc.select(range(min(SAMPLE_PAGES, page_count)))
                path = Path(tmp) / "sample.pdf"
                doc.save(path)
            run_child(
                lambda: None,
                {
                    "path": str(path),
                    "fmt": fmt,
                    "params": pdf_params(
                        {**part, "extract_image_block_types": []}, Path(tmp) / "crops"
                    )
                    if pdf
                    else {},
                    "out_dir": tmp,
                    "render_dpi": part["render_dpi"],
                },
            )
            raw = json.loads((Path(tmp) / "elements_raw_unstructured.json").read_text())
            pages, enriched = enriched_elements(
                raw, doc, fmt, settings["formula_heuristics_enabled"]
            )
            pages_sampled = len(doc) if pdf else None
        with session_scope() as session:
            if session.get(PartitionSample, sample_id) is None:
                return  # the document was deleted while the sample ran: write no orphan file
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_file = target.with_suffix(".part")
        tmp_file.write_text(
            json.dumps(
                {"schema_version": 1, "pages": pages, "elements": enriched},
                ensure_ascii=False,
            )
        )
        os.replace(tmp_file, target)
        outcome = {
            "status": "completed",
            "counts": counts(enriched),
            "pages_sampled": pages_sampled,
            "page_count": page_count,
        }
    except Exception as exc:
        correlation_id = uuid.uuid4().hex
        log.exception("sample partition failed correlation_id=%s", correlation_id)
        shown = (
            str(exc)
            if isinstance(exc, StageError)
            else "The sample partition failed unexpectedly. The worker log has the error."
        )
        outcome = {
            "status": "failed",
            "error": {
                "code": "partition_failed",
                "message": shown,
                "correlation_id": correlation_id,
            },
        }
    write_with_retry(
        lambda s: s.execute(
            update(PartitionSample)
            .where(PartitionSample.id == sample_id)
            .values(**outcome, finished_at=datetime.now(UTC))
        )
    )


STAGES.setdefault("partition", partition_stage)

if __name__ == "__main__":
    partition_child(**json.loads(sys.argv[1]))
