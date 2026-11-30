"""PyMuPDF page sizes and region crops. Boxes are unrotated, CropBox-relative points (top-left origin)."""

import math

import pymupdf


def page_infos(doc: pymupdf.Document) -> list[dict]:
    """Per page size in the unrotated space (`page.rect` is the displayed, CropBox-relative rect)."""
    infos = []
    for page in doc:
        w, h = page.rect.width, page.rect.height
        if page.rotation in (90, 270):
            w, h = h, w
        infos.append(
            {
                "page_number": page.number + 1,
                "width_pts": w,
                "height_pts": h,
                "rotation": page.rotation,
            }
        )
    return infos


def render_clip(
    page: pymupdf.Page, bbox: list[float], padding: float, dpi: int, max_pixels: int
) -> tuple[bytes, int, int, dict] | None:
    """Render `bbox` (plus padding) as PNG; None when the box has no area inside the page."""
    padded = pymupdf.Rect(bbox) + (-padding, -padding, padding, padding)
    clip = (
        padded * page.rotation_matrix
    ) & page.rect  # get_pixmap clips in displayed space
    if clip.is_empty:
        return None
    pixels = (clip.width * dpi / 72) * (clip.height * dpi / 72)
    dpi_used = (
        dpi
        if pixels <= max_pixels
        else math.floor(dpi * math.sqrt(max_pixels / pixels))
    )
    pix = page.get_pixmap(dpi=dpi_used, clip=clip)
    provenance = {
        "dpi_requested": dpi,
        "dpi_used": dpi_used,
        "downscaled": dpi_used != dpi,
        "clip": [clip.x0, clip.y0, clip.x1, clip.y1],
    }
    return pix.tobytes("png"), pix.width, pix.height, provenance
