"""S4: Unstructured pixel coordinates -> PyMuPDF points, region crops, and rotation / CropBox behaviour."""

import statistics
import tempfile
from pathlib import Path

import numpy as np
import pymupdf
from common import ROOT, cached_partition, paper_path, write_result

ASSETS = ROOT / "docs" / "spike-assets"
CROP_DPI = 110


def px_to_pt(el, page: pymupdf.Page) -> pymupdf.Rect:
    """Pixel box -> rect in the space of page.get_text() (unrotated, origin at the CropBox corner).

    S4 finding: hi_res lays out the page unrotated, so the scale uses the unrotated page size.
    """
    c = el.metadata.coordinates
    xs, ys = [p[0] for p in c.points], [p[1] for p in c.points]
    w, h = (page.rect.height, page.rect.width) if page.rotation in (90, 270) else (page.rect.width, page.rect.height)
    return pymupdf.Rect(
        min(xs) * w / c.system.width,
        min(ys) * h / c.system.height,
        max(xs) * w / c.system.width,
        max(ys) * h / c.system.height,
    )


def to_clip(rect: pymupdf.Rect, page: pymupdf.Page) -> pymupdf.Rect:
    """Unrotated-space rect -> the displayed (rotated) space that get_pixmap(clip=) uses; identity at rotation 0."""
    return rect * page.rotation_matrix


def iou(a: pymupdf.Rect, b: pymupdf.Rect) -> float:
    inter = (a & b).get_area()
    return inter / (a.get_area() + b.get_area() - inter) if inter > 0 else 0.0


def words_inside(page: pymupdf.Page, rect: pymupdf.Rect) -> pymupdf.Rect | None:
    boxes = [
        pymupdf.Rect(w[:4])
        for w in page.get_text("words")
        if rect.contains(pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2))
    ]
    if not boxes:
        return None
    out = boxes[0]
    for b in boxes[1:]:
        out |= b
    return out


def crop(page: pymupdf.Page, rect: pymupdf.Rect, name: str) -> dict:
    ASSETS.mkdir(parents=True, exist_ok=True)
    pix = page.get_pixmap(clip=to_clip(rect, page), dpi=CROP_DPI)
    path = ASSETS / name
    pix.save(path)
    return {
        "file": f"docs/spike-assets/{name}",
        "rect_pt": [round(v, 1) for v in rect],
        "px": [pix.width, pix.height],
        "bytes": path.stat().st_size,
    }


def real_paper() -> dict:
    els = cached_partition()
    doc = pymupdf.open(paper_path())
    systems = {
        (
            e.metadata.coordinates.system.__class__.__name__,
            e.metadata.coordinates.system.width,
            e.metadata.coordinates.system.height,
        )
        for e in els
        if e.metadata.coordinates
    }
    ratios = {(round(s[1] / doc[0].rect.width, 4), round(s[2] / doc[0].rect.height, 4)) for s in systems}
    no_coords = sum(1 for e in els if not e.metadata.coordinates)

    ious = []
    for e in els:
        if e.category in ("NarrativeText", "ListItem", "Title") and e.metadata.coordinates:
            page = doc[e.metadata.page_number - 1]
            r = px_to_pt(e, page)
            tight = words_inside(page, r)
            if tight:
                ious.append(iou(r, tight))

    def first(cat, page, idx=0):
        return [e for e in els if e.category == cat and e.metadata.page_number == page][idx]

    fig1 = first("Image", 3)
    fig2a, fig2b = [e for e in els if e.category == "Image" and e.metadata.page_number == 4]
    eq1 = first("Formula", 4)
    p3, p4 = doc[2], doc[3]
    r2 = px_to_pt(fig2a, p4) | px_to_pt(fig2b, p4)
    crops = {
        "figure1": crop(p3, px_to_pt(fig1, p3), "fig1-transformer-architecture.png"),
        "figure2": crop(p4, r2, "fig2-attention.png"),
        "equation1": crop(p4, px_to_pt(eq1, p4), "eq1-attention.png"),
    }
    return {
        "coordinate_systems_seen": sorted(map(str, systems)),
        "elements": len(els),
        "elements_without_coordinates": no_coords,
        "layout_over_page_pt_ratio": sorted(map(str, ratios)),
        "pdf_page_size_pt": [doc[0].rect.width, doc[0].rect.height],
        "text_elements_checked": len(ious),
        "iou_vs_pymupdf_words_median": round(statistics.median(ious), 3),
        "iou_vs_pymupdf_words_min": round(min(ious), 3),
        "iou_vs_pymupdf_words_below_0.5": sum(i < 0.5 for i in ious),
        "crops": crops,
        "example_conversion": {
            "element": fig1.text[:30] or "Image",
            "px_points": fig1.metadata.coordinates.points,
            "pt_rect": [round(v, 1) for v in px_to_pt(fig1, p3)],
        },
    }


def red_bbox(pix: pymupdf.Pixmap) -> tuple[int, int, int, int] | None:
    xs, ys = [], []
    for y in range(pix.height):
        for x in range(pix.width):
            r, g, b = pix.pixel(x, y)[:3]
            if r > 200 and g < 60 and b < 60:
                xs.append(x), ys.append(y)
    return (min(xs), min(ys), max(xs) + 1, max(ys) + 1) if xs else None


def red_fraction(pix: pymupdf.Pixmap) -> float:
    px = [pix.pixel(x, y)[:3] for y in range(pix.height) for x in range(pix.width)]
    return round(sum(1 for r, g, b in px if r > 200 and g < 60 and b < 60) / len(px), 3)


def synthetic(tmp: Path) -> dict:
    """A 612x792 page with a red square at (100,100)-(200,160) in unrotated, top-left coordinates and a text label."""
    out: dict = {}
    square = pymupdf.Rect(100, 100, 200, 160)

    def make(path: Path, rotation=0, cropbox=None):
        d = pymupdf.open()
        p = d.new_page(width=612, height=792)
        p.draw_rect(square, color=None, fill=(1, 0, 0))
        p.insert_text((100, 90), "MARKER", fontsize=12)
        if cropbox:
            p.set_cropbox(cropbox)
        if rotation:
            p.set_rotation(rotation)
        d.save(path)
        return path

    from pdf2image import convert_from_path

    cases = {
        "unrotated": dict(),
        "rotate90": dict(rotation=90),
        "rotate270": dict(rotation=270),
        "cropbox_50_60_400_500": dict(cropbox=pymupdf.Rect(50, 60, 400, 500)),
        "cropbox_and_rotate90": dict(rotation=90, cropbox=pymupdf.Rect(50, 60, 400, 500)),
    }
    for name, kw in cases.items():
        path = make(tmp / f"{name}.pdf", **kw)
        page = pymupdf.open(path)[0]
        full = page.get_pixmap(dpi=72)
        pm_red = red_bbox(full)
        # What Unstructured sees: poppler (pdf2image) renders the page; compare its red box with PyMuPDF's.
        pop = convert_from_path(str(path), dpi=72)[0]
        px = pop.convert("RGB").load()
        xs, ys = [], []
        for y in range(pop.height):
            for x in range(pop.width):
                r, g, b = px[x, y]
                if r > 200 and g < 60 and b < 60:
                    xs.append(x), ys.append(y)
        pop_red = (min(xs), min(ys), max(xs) + 1, max(ys) + 1) if xs else None
        displayed = pymupdf.Rect(pm_red) if pm_red else None
        words = [w[:5] for w in page.get_text("words")]
        # Crop by the red box read from the rendered (displayed) image: a pure-red crop means no derotation is needed.
        clip_ok = red_fraction(page.get_pixmap(clip=displayed, dpi=72)) if displayed else None
        # Unrotated, CropBox-relative square times rotation_matrix should land on the displayed red box.
        origin = pymupdf.Point(page.cropbox.x0, page.cropbox.y0)
        unrot_square = pymupdf.Rect(
            square.x0 - origin.x, square.y0 - origin.y, square.x1 - origin.x, square.y1 - origin.y
        )
        mapped = unrot_square * page.rotation_matrix
        out[name] = {
            "page_rect": [round(v, 1) for v in page.rect],
            "mediabox": [round(v, 1) for v in page.mediabox],
            "cropbox": [round(v, 1) for v in page.cropbox],
            "rotation": page.rotation,
            "rotation_matrix": [round(v, 3) for v in page.rotation_matrix],
            "derotation_matrix": [round(v, 3) for v in page.derotation_matrix],
            "poppler_image_px_at_72dpi": [pop.width, pop.height],
            "red_bbox_pymupdf_render": pm_red,
            "red_bbox_poppler_render": pop_red,
            "poppler_matches_pymupdf": pm_red is not None
            and pop_red is not None
            and all(abs(a - b) <= 1 for a, b in zip(pm_red, pop_red, strict=True)),
            "marker_word_bbox_from_get_text": [round(v, 1) for v in words[0][:4]] if words else None,
            "red_fraction_of_crop_using_displayed_box_as_clip": clip_ok,
            "square_in_cropbox_relative_unrotated_pt": [round(v, 1) for v in unrot_square],
            "that_square_times_rotation_matrix": [round(v, 1) for v in mapped],
            "rotation_matrix_maps_square_onto_render": bool(displayed)
            and all(abs(a - b) <= 1 for a, b in zip(mapped, displayed, strict=True)),
        }
    return out


def hi_res_on_synthetic(tmp: Path) -> dict:
    """Run hi_res on a text page with rotation / CropBox and compare converted boxes with PyMuPDF's word boxes."""
    from unstructured.partition.pdf import partition_pdf

    para = (
        "Self-attention relates different positions of a single sequence in order to compute a representation of "
        "the sequence. It has been used successfully in a variety of tasks including reading comprehension and "
        "abstractive summarization. " * 3
    )
    cases = {
        "plain": {},
        "cropbox_50_60_400_500": dict(cropbox=pymupdf.Rect(50, 60, 400, 500)),
        "rotate90": dict(rotation=90),
        "cropbox_and_rotate90": dict(rotation=90, cropbox=pymupdf.Rect(50, 60, 400, 500)),
    }
    out = {}
    for name, kw in cases.items():
        d = pymupdf.open()
        p = d.new_page(width=612, height=792)
        p.insert_textbox(pymupdf.Rect(100, 150, 500, 330), para, fontsize=11)
        if kw.get("cropbox"):
            p.set_cropbox(kw["cropbox"])
        if kw.get("rotation"):
            p.set_rotation(kw["rotation"])
        path = tmp / f"text-{name}.pdf"
        d.save(path)
        page = pymupdf.open(path)[0]
        els = partition_pdf(filename=str(path), strategy="hi_res", languages=["eng"])
        words = pymupdf.Rect(page.get_text("words")[0][:4])
        for w in page.get_text("words"):
            words |= pymupdf.Rect(w[:4])
        els = [e for e in els if e.metadata.coordinates]
        big = max(els, key=lambda e: len(e.text))
        c = big.metadata.coordinates
        a = px_to_pt(big, page)
        full = page.get_pixmap(dpi=72)
        arr = np.frombuffer(full.samples, dtype=np.uint8).reshape(full.height, full.width, full.n)[..., :3]
        ys, xs = np.where((arr < 200).any(axis=2))
        ink = pymupdf.Rect(xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
        naive = pymupdf.Rect(
            min(p[0] for p in c.points) * page.rect.width / c.system.width,
            min(p[1] for p in c.points) * page.rect.height / c.system.height,
            max(p[0] for p in c.points) * page.rect.width / c.system.width,
            max(p[1] for p in c.points) * page.rect.height / c.system.height,
        )
        out[name] = {
            "rotation": page.rotation,
            "page_rect_pt": [round(v, 1) for v in page.rect],
            "layout_px": [c.system.width, c.system.height],
            "scale_px_per_pt_x_y_using_page_rect": [
                round(c.system.width / page.rect.width, 3),
                round(c.system.height / page.rect.height, 3),
            ],
            "element_points_px": [[round(x), round(y)] for x, y in c.points],
            "converted_unrotated_size_pt": [round(v, 1) for v in a],
            "get_text_words_union_pt": [round(v, 1) for v in words],
            "iou_vs_get_text_words": round(iou(a, words), 3),
            "displayed_ink_bbox_pt_at_72dpi": [round(v, 1) for v in ink],
            "iou_displayed_ink_vs_to_clip": round(iou(ink, to_clip(a, page)), 3),
            "iou_displayed_ink_vs_naive_page_rect_scale_no_rotation_matrix": round(iou(ink, naive), 3),
        }
    return out


def origin_test(tmp: Path) -> dict:
    d = pymupdf.open()
    p = d.new_page(width=612, height=792)
    p.draw_rect(pymupdf.Rect(0, 0, 50, 50), color=None, fill=(1, 0, 0))
    p.insert_text((100, 100), "TOPWORD", fontsize=12)
    pix = p.get_pixmap(dpi=72)
    y0 = next(w[1] for w in p.get_text("words") if w[4] == "TOPWORD")
    return {
        "pixel(5,5)": pix.pixel(5, 5)[:3],
        "pixel(5,height-5)": pix.pixel(5, pix.height - 5)[:3],
        "word_inserted_at_baseline_y_100_has_y0": round(y0, 1),
        "origin": "top-left, y grows downward" if pix.pixel(5, 5)[:3] == (255, 0, 0) and y0 < 100 else "unexpected",
    }


def main() -> None:
    with tempfile.TemporaryDirectory() as t:
        write_result(
            "s04-coords",
            {
                "pymupdf": pymupdf.__version__,
                "real_paper": real_paper(),
                "origin_test_unrotated": origin_test(Path(t)),
                "synthetic": synthetic(Path(t)),
                "hi_res_on_synthetic": hi_res_on_synthetic(Path(t)),
            },
        )


if __name__ == "__main__":
    main()
