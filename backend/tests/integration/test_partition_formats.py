"""DOCX, HTML and TXT through the real partition stage with real Unstructured and no model (worker image)."""

import json
import shutil
from pathlib import Path

import pytest
from sqlalchemy import select, text, update
from test_partition_stage import DOC, artifacts, final_dir, run_stage, status

from app.config import get_settings
from app.db import session_scope
from app.models import Document, StageExecution

pytestmark = pytest.mark.integration
FIXTURES = Path(__file__).parent.parent / "fixtures"


def store(fmt: str, source: Path | None = None) -> None:
    """Point the seeded document at `source` (default: the tiny fixture of `fmt`) stored under `fmt`."""
    rel = f"documents/{DOC}/original.{fmt}"
    path = Path(get_settings().storage_root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(source or FIXTURES / f"tiny.{fmt}", path)
    with session_scope(write=True) as s:
        s.execute(
            update(Document)
            .where(Document.id == DOC)
            .values(format=fmt, file_path=rel, page_count=1 if fmt == "pdf" else None)
        )


def run(env, fmt: str) -> tuple[str, dict, dict]:
    """Run the stage on the fixture; return the run id, raw wrapper and enriched file."""
    store(fmt)
    run_id = run_stage(env)
    assert status(run_id) == "completed"
    final = final_dir(run_id)
    return (
        run_id,
        json.loads((final / "elements_raw.json").read_text()),
        json.loads((final / "elements.json").read_text()),
    )


@pytest.mark.parametrize("fmt", ["docx", "html", "txt"])
def test_format_yields_ordered_elements_without_coordinates(env, sent, fmt):
    """AC13/AC14: raw and enriched JSON, categories and order, no boxes, char offsets, no PDF-only artifacts."""
    run_id, raw, enriched = run(env, fmt)
    elements = enriched["elements"]
    assert raw["partitioner"]["format"] == fmt and raw["pages"] == []
    assert [e["order"] for e in elements] == list(range(len(elements))) != []
    assert all(e["category"] and e["bbox_pts"] is None for e in elements)
    assert all(e["char_offset"] for e in elements if e["text"])
    assert {r.kind for r in artifacts(run_id)} == {
        "raw_partition_json",
        "elements_enriched",
    }
    assert "Image" not in {e["category"] for e in elements}


@pytest.mark.parametrize("fmt", ["docx", "html"])
def test_table_html_is_kept(env, sent, fmt):
    """AC13: a table element keeps its text_as_html."""
    _, _, enriched = run(env, fmt)
    tables = [e for e in enriched["elements"] if e["category"] == "Table"]
    assert tables and all("<table" in t["text_as_html"] for t in tables)


def test_html_script_and_style_content_is_not_an_element(env, sent):
    """AC13: script and style text never becomes an element."""
    _, raw, _ = run(env, "html")
    dump = json.dumps(raw["elements"])
    assert "SCRIPT_MARKER_7f3a" not in dump and "STYLE_MARKER_9c1e" not in dump


def failure(run_id: str) -> dict:
    """The error stored on the failed partition stage."""
    with session_scope() as s:
        return (
            s.scalars(
                select(StageExecution).where(
                    StageExecution.run_id == run_id, StageExecution.stage == "partition"
                )
            )
            .one()
            .error
        )


@pytest.mark.parametrize("fmt", ["pdf", "docx", "html", "txt"])
def test_bytes_that_do_not_match_the_format_fail_naming_it(env, sent, tmp_path, fmt):
    """AC15: stored bytes that are not the stored format fail the run with a message naming the format."""
    bad = tmp_path / "bad"
    bad.write_bytes(b"\x00 not a document")
    store(fmt, bad)
    run_id = run_stage(env)
    assert status(run_id) == "failed"
    assert fmt.upper() in failure(run_id)["message"] and artifacts(run_id) == []


def test_unknown_format_fails_naming_the_format(env, sent):
    """AC15: a format the dispatcher does not know fails the run."""
    store("txt")
    with session_scope(write=True) as s:
        s.execute(text("PRAGMA ignore_check_constraints = ON"))
        s.execute(update(Document).where(Document.id == DOC).values(format="rtf"))
    run_id = run_stage(env)
    assert status(run_id) == "failed" and "rtf" in failure(run_id)["message"]
