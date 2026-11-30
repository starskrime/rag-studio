"""Real hi_res partitioning of small generated PDFs through the real stage (worker image only)."""

import json
from pathlib import Path

import pymupdf
import pytest
from test_partition_stage import DOC, artifacts, final_dir, run_stage, status

from app.config import get_settings

pytestmark = pytest.mark.slow
YELLOW = (250, 200, 30)  # the picture's inner rectangle in make_layout_pdf


def _has_yellow(data: bytes) -> bool:
    pix = pymupdf.Pixmap(data)
    return any(
        all(abs(a - b) < 40 for a, b in zip(pix.pixel(x, y)[:3], YELLOW, strict=True))
        for x in range(0, pix.width, 4)
        for y in range(0, pix.height, 4)
    )


@pytest.fixture
def stored_pdf(env, make_layout_pdf):
    """Return a function that writes a generated PDF where the seeded document row points."""

    def store(**kwargs) -> None:
        path = Path(get_settings().storage_root) / f"documents/{DOC}/original.pdf"
        path.parent.mkdir(parents=True)
        make_layout_pdf(path, with_image_and_table=True, **kwargs)

    return store


@pytest.mark.parametrize("rotation", [0, 90])
def test_picture_crop_shows_the_picture_on_unrotated_and_rotated_pages(
    env, sent, stored_pdf, rotation
):
    """AC6: the stored image crop of a real run contains the known picture, whatever the page rotation."""
    stored_pdf(rotation=rotation)
    run_id = run_stage(env)
    assert status(run_id) == "completed"
    rows = artifacts(run_id)
    final = final_dir(run_id)
    crops = [r for r in rows if r.kind == "image"]
    assert crops
    assert any(
        _has_yellow((final / r.relative_path.rsplit("/", 1)[1]).read_bytes())
        for r in crops
    )
    elements = json.loads((final / "elements.json").read_text())["elements"]
    page = json.loads((final / "elements_raw.json").read_text())["pages"][0]
    assert page["rotation"] == rotation and page["width_pts"] == 612
    assert all(e["bbox_pts"][2] <= 612 + 1 for e in elements if e["bbox_pts"])


def test_cropbox_page_completes_with_boxes_in_the_cropped_frame(env, sent, stored_pdf):
    """A CropBox page runs end to end; its page size is the cropped size (wrong native boxes are a documented limit)."""
    stored_pdf(cropbox=(50, 60, 400, 500))
    run_id = run_stage(env)
    assert status(run_id) == "completed"
    page = json.loads((final_dir(run_id) / "elements_raw.json").read_text())["pages"][0]
    assert (page["width_pts"], page["height_pts"]) == (350, 440)
