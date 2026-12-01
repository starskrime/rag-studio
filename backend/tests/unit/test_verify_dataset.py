import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pymupdf
import pytest

SCRIPT = Path(__file__).parents[2] / "scripts/verify_dataset.py"
REAL_PDF = Path(__file__).parents[3] / "examples/data/attention-is-all-you-need.pdf"
spec = importlib.util.spec_from_file_location("verify_dataset", SCRIPT)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Hello Transformer")
    path = tmp_path / "tiny.pdf"
    doc.save(path)
    return path


def run(tmp_path: Path, pdf: Path, *, sha=None, anchored=True, **anchor) -> int:
    sha = sha or hashlib.sha256(pdf.read_bytes()).hexdigest()
    base = {"document_sha256": sha, "page": 1, "quote": "Hello Transformer"}
    anchors = [base | anchor] if anchored else []
    seed = {
        "source_manifest": [{"document_sha256": sha, "filename": pdf.name}],
        "cases": [
            {
                "case_id": "c1",
                "question": "q",
                "modality": "text",
                "category": "x",
                "difficulty": "easy",
                "answerable": True,
                "evidence_anchors": anchors,
            }
        ],
    }
    path = tmp_path / "seed.json"
    path.write_text(json.dumps(seed))
    return verify.main([str(path), str(pdf)])


def test_present_quote_with_real_bbox_passes(tmp_path, pdf) -> None:
    """A quote found on its page with a bbox from search_for exits 0."""
    box = pymupdf.open(pdf)[0].search_for("Hello Transformer")[0]
    bbox = {"x0": box.x0, "y0": box.y0, "x1": box.x1, "y1": box.y1}
    assert run(tmp_path, pdf, bbox=bbox) == 0


def test_wrong_sha_names_the_manifest_file(tmp_path, pdf, capsys) -> None:
    """A PDF whose sha differs from the manifest fails and names the manifest entry."""
    assert run(tmp_path, pdf, sha="0" * 64) == 1
    assert "tiny.pdf" in capsys.readouterr().out


def test_missing_quote_names_the_case(tmp_path, pdf, capsys) -> None:
    """A quote absent from its page fails and prints the case id."""
    assert run(tmp_path, pdf, quote="not on the page") == 1
    assert "c1" in capsys.readouterr().out


def test_bbox_outside_the_page_fails(tmp_path, pdf) -> None:
    """A bbox beyond the page rectangle fails."""
    assert run(tmp_path, pdf, bbox={"x0": 700, "y0": 700, "x1": 800, "y1": 800}) == 1


def test_bbox_away_from_the_quote_fails(tmp_path, pdf) -> None:
    """A bbox inside the page that overlaps no located quote fails."""
    assert run(tmp_path, pdf, bbox={"x0": 300, "y0": 500, "x1": 400, "y1": 600}) == 1


def test_answerable_case_without_anchors_fails(tmp_path, pdf) -> None:
    """An answerable case with no anchors fails validation."""
    assert run(tmp_path, pdf, anchored=False) == 1


@pytest.mark.slow
def test_verify_dataset_on_real_pdf() -> None:
    """The shipped seed's quotes and boxes all hold on the downloaded paper (the DoD run)."""
    if not REAL_PDF.exists():
        pytest.skip("download the PDF first")
    seed = SCRIPT.parents[1] / "app/evaluation/transformer-v1.json"
    done = subprocess.run(
        [sys.executable, str(SCRIPT), str(seed), str(REAL_PDF)],
        check=False,
        capture_output=True,
        text=True,
        cwd=SCRIPT.parents[1],
    )
    assert done.returncode == 0, done.stdout
    assert (
        "bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697"
        in done.stdout
    )
    assert "arXiv:1706.03762v7" in done.stdout
