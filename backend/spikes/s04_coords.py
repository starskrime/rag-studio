"""S4: Unstructured pixel coordinates -> PyMuPDF points, region crops, and rotation / CropBox behaviour."""

import statistics
import tempfile
from functools import reduce
from pathlib import Path

import numpy as np
import pymupdf
from common import (
    ROOT,
    cached_partition,
    hi_res_partition,
    iou,
    paper_path,
    write_result,
)

ASSETS = ROOT / "docs" / "spike-assets"
ASSETS.mkdir(parents=True, exist_ok=True)
CROP_DPI = 110


def pt_rect(el, w: float, h: float) -> pymupdf.Rect:
    """Pixel box -> points on a page of size w x h: x_pt = x_px * w / layout_width, same for y."""
    c = el.metadata.coordinates
    xs, ys = [p[0] for p in c.points], [p[1] for p in c.points]
    return pymupdf.Rect(
        min(xs) * w / c.system.width,
        min(ys) * h / c.system.height,
        max(xs) * w / c.system.width,
        max(ys) * h / c.system.height,
    )


def bounding_rect(mask: np.ndarray) -> pymupdf.Rect:
    """Bounding Rect of the True pixels of a mask (where something is displayed)."""
    ys, xs = np.where(mask)
    return pymupdf.Rect(xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)


def words_union(page, region=None) -> pymupdf.Rect:
    """Union of the word boxes of a page, optionally only the words whose centre lies inside region."""
    boxes = [pymupdf.Rect(w[:4]) for w in page.get_text("words")]
    return reduce(
        lambda a, b: a | b,
        [
            b
            for b in boxes
            if region is None or region.contains(b.tl + (b.br - b.tl) / 2)
        ],
    )


# --- Real paper -------------------------------------------------------------------------------------------------
elements = cached_partition()
doc = pymupdf.open(paper_path())
systems = {
    (
        e.metadata.coordinates.system.__class__.__name__,
        e.metadata.coordinates.system.width,
        e.metadata.coordinates.system.height,
    )
    for e in elements
}
text_els = [e for e in elements if e.category in ("NarrativeText", "ListItem", "Title")]
ious = []
for e in text_els:
    page = doc[e.metadata.page_number - 1]
    r = pt_rect(e, page.rect.width, page.rect.height)
    ious.append(iou(r, words_union(page, r)))

images = {
    p: [e for e in elements if e.category == "Image" and e.metadata.page_number == p]
    for p in (3, 4)
}
tables = [e for e in elements if e.category == "Table"]
formula = next(
    e for e in elements if e.category == "Formula" and e.metadata.page_number == 4
)
crop_specs = {  # name -> (page number, elements whose boxes are united)
    "fig1-transformer-architecture.png": (3, images[3][:1]),
    "fig2-attention.png": (4, images[4]),
    "eq1-attention.png": (4, [formula]),
    "table1.png": (tables[0].metadata.page_number, tables[:1]),
}
crops = {}
for name, (pno, els) in crop_specs.items():
    page = doc[pno - 1]
    rect = reduce(
        lambda a, b: a | b, [pt_rect(e, page.rect.width, page.rect.height) for e in els]
    )
    pix = page.get_pixmap(clip=rect, dpi=CROP_DPI)
    pix.save(ASSETS / name)
    crops[name] = {
        "page": pno,
        "rect_pt": [round(v, 1) for v in rect],
        "px": [pix.width, pix.height],
        "bytes": (ASSETS / name).stat().st_size,
    }

# --- Origin on an unrotated page: red square at the top-left corner, a word at baseline y=100 ---------------------
d = pymupdf.open()
p = d.new_page(width=612, height=792)
p.draw_rect(pymupdf.Rect(0, 0, 50, 50), color=None, fill=(1, 0, 0))
p.insert_text((100, 100), "TOPWORD", fontsize=12)
pix = p.get_pixmap(dpi=72)
origin = {
    "pixel(5,5)": pix.pixel(5, 5)[:3],
    "pixel(5,height-5)": pix.pixel(5, pix.height - 5)[:3],
    "word_y0_for_baseline_100": round(
        next(w[1] for w in p.get_text("words") if w[4] == "TOPWORD"), 1
    ),
}

# --- Synthetic rotation / CropBox cases: red square at (100,100)-(200,160), text paragraph below it ---------------
square = pymupdf.Rect(100, 100, 200, 160)
paragraph = (
    "Self-attention relates different positions of a single sequence in order to compute a representation "
    "of the sequence. It has been used successfully in a variety of tasks including reading comprehension "
    "and abstractive summarization. "
) * 3
cases = {
    "unrotated": (0, None),
    "rotate90": (90, None),
    "rotate270": (270, None),
    "cropbox_50_60_400_500": (0, pymupdf.Rect(50, 60, 400, 500)),
    "cropbox_and_rotate90": (90, pymupdf.Rect(50, 60, 400, 500)),
}
synthetic = {}
with tempfile.TemporaryDirectory() as tmp:
    for name, (rotation, cropbox) in cases.items():
        d = pymupdf.open()
        p = d.new_page(width=612, height=792)
        p.draw_rect(square, color=None, fill=(1, 0, 0))
        p.insert_textbox(pymupdf.Rect(100, 220, 500, 400), paragraph, fontsize=11)
        if cropbox:
            p.set_cropbox(cropbox)
        p.set_rotation(rotation)
        path = Path(tmp) / f"{name}.pdf"
        d.save(path)

        page = pymupdf.open(path)[0]
        shot = page.get_pixmap(dpi=72)
        rgb = np.frombuffer(shot.samples, dtype=np.uint8).reshape(
            shot.height, shot.width, shot.n
        )[..., :3]
        red = bounding_rect(
            (rgb[..., 0] > 200) & (rgb[..., 1] < 60) & (rgb[..., 2] < 60)
        )
        ink = bounding_rect((rgb < 120).all(axis=2))
        crop = page.get_pixmap(clip=red, dpi=72)
        clip = np.frombuffer(crop.samples, dtype=np.uint8).reshape(-1, crop.n)[:, :3]
        # CropBox-relative, unrotated square -> displayed
        mapped = (square - tuple(page.cropbox.tl) * 2) * page.rotation_matrix

        big = max(
            hi_res_partition(path, Path(tmp) / f"{name}-crops"),
            key=lambda e: len(e.text),
        )
        w, h = (
            (page.rect.height, page.rect.width)
            if rotation in (90, 270)
            else (page.rect.width, page.rect.height)
        )
        converted = pt_rect(big, w, h)  # unrotated-size scale
        naive = pt_rect(big, page.rect.width, page.rect.height)  # page.rect scale
        synthetic[name] = {
            "page_rect": list(page.rect),
            "mediabox": list(page.mediabox),
            "cropbox": list(page.cropbox),
            "rotation_matrix": [round(v, 3) for v in page.rotation_matrix],
            "layout_px": [
                big.metadata.coordinates.system.width,
                big.metadata.coordinates.system.height,
            ],
            "red_square_displayed": list(red),
            "square_times_rotation_matrix": list(mapped),
            "rotation_matrix_maps_square": all(
                abs(a - b) <= 1 for a, b in zip(mapped, red, strict=True)
            ),
            "red_fraction_of_crop_with_displayed_box_as_clip": round(
                float((clip[:, 0] > 200).mean()), 3
            ),
            "converted_unrotated_size_pt": [round(v, 1) for v in converted],
            "get_text_words_union_pt": [round(v, 1) for v in words_union(page)],
            "iou_converted_vs_get_text_words": round(
                iou(converted, words_union(page)), 3
            ),
            "iou_displayed_ink_vs_converted_times_rotation_matrix": round(
                iou(ink, converted * page.rotation_matrix), 3
            ),
            "iou_displayed_ink_vs_naive_page_rect_scale": round(iou(ink, naive), 3),
        }

write_result(
    "s04-coords",
    {
        "pymupdf": pymupdf.__version__,
        "coordinate_systems_seen": sorted(map(str, systems)),
        "elements": len(elements),
        "elements_without_coordinates": sum(
            1 for e in elements if not e.metadata.coordinates
        ),
        "pdf_page_size_pt": list(doc[0].rect.br),
        "layout_over_page_ratio": round(next(iter(systems))[1] / doc[0].rect.width, 4),
        "text_elements_checked": len(ious),
        "iou_vs_get_text_words": {
            "median": round(statistics.median(ious), 3),
            "min": round(min(ious), 3),
            "below_0.5": sum(i < 0.5 for i in ious),
        },
        "example_figure1_px": [
            list(pt) for pt in images[3][0].metadata.coordinates.points
        ],
        "crops": crops,
        "origin_test_unrotated": origin,
        "synthetic": synthetic,
    },
)
