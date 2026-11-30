"""Unit tests for PyMuPDF page sizes and region crops (geometry on rotated and CropBox pages)."""

import pymupdf
import pytest

from app.ingestion.render import page_infos, render_clip

RED_BOX = (
    100,
    100,
    200,
    160,
)  # points, top-left origin, unrotated, from make_layout_pdf
CROPBOX = (50, 60, 400, 500)


def _red_bounds(png: bytes) -> tuple[int, int, int, int]:
    pix = pymupdf.Pixmap(png)
    red = [
        (x, y)
        for y in range(pix.height)
        for x in range(pix.width)
        if pix.pixel(x, y)[:3] == (255, 0, 0)
    ]
    xs, ys = [p[0] for p in red], [p[1] for p in red]
    return min(xs), min(ys), max(xs) + 1, max(ys) + 1


@pytest.mark.parametrize(
    ("rotation", "cropbox"),
    [(0, None), (90, None), (0, CROPBOX), (90, CROPBOX)],
)
def test_crop_contains_known_rectangle_within_one_point(
    make_layout_pdf, tmp_path, rotation, cropbox
):
    """AC6: the unrotated, CropBox-relative bbox renders the red rectangle at the expected spot."""
    path = make_layout_pdf(tmp_path / "p.pdf", rotation=rotation, cropbox=cropbox)
    ox, oy = (cropbox[0], cropbox[1]) if cropbox else (0, 0)
    bbox = (RED_BOX[0] - ox, RED_BOX[1] - oy, RED_BOX[2] - ox, RED_BOX[3] - oy)
    with pymupdf.open(path) as doc:
        png, w, h, prov = render_clip(doc[0], bbox, 10, 72, 25_000_000)
    rw, rh = (60, 100) if rotation == 90 else (100, 60)
    x0, y0, x1, y1 = _red_bounds(png)
    assert (w, h) == (rw + 20, rh + 20)
    for got, want in zip((x0, y0, x1, y1), (10, 10, 10 + rw, 10 + rh), strict=True):
        assert abs(got - want) <= 1
    assert prov["downscaled"] is False


def test_page_infos_use_unrotated_cropbox_relative_size(make_layout_pdf, tmp_path):
    """Page size is reported in the unrotated space, after the CropBox, whatever /Rotate says."""
    path = make_layout_pdf(tmp_path / "p.pdf", rotation=90, cropbox=CROPBOX)
    with pymupdf.open(path) as doc:
        assert page_infos(doc) == [
            {"page_number": 1, "width_pts": 350, "height_pts": 440, "rotation": 90}
        ]


def test_out_of_page_box_returns_none(make_layout_pdf, tmp_path):
    """A box outside the page, or with no area, renders nothing instead of raising."""
    path = make_layout_pdf(tmp_path / "p.pdf")
    with pymupdf.open(path) as doc:
        assert render_clip(doc[0], (700, 800, 750, 850), 0, 72, 1_000_000) is None
        assert render_clip(doc[0], (100, 100, 100, 160), 0, 72, 1_000_000) is None


def test_oversized_crop_is_downscaled_and_recorded(make_layout_pdf, tmp_path):
    """A crop above max_pixels is rendered at a lower dpi and provenance says so."""
    path = make_layout_pdf(tmp_path / "p.pdf")
    with pymupdf.open(path) as doc:
        _, w, h, prov = render_clip(doc[0], RED_BOX, 0, 300, 10_000)
    assert w * h <= 10_000 * 1.05  # pixmap sizes round up
    assert prov["downscaled"] is True
    assert prov["dpi_requested"] == 300
    assert prov["dpi_used"] < 300
