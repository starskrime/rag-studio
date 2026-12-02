import json
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.artifacts import artifact_file
from app.db import session_scope
from app.errors import ApiError
from app.ingestion.pipeline import get_run
from app.models import Artifact

router = APIRouter(tags=["elements"])

TEXT_PREVIEW_CHARS = 500


class ElementPage(BaseModel):
    """Elements of one run. Text and `text_as_html` come from the uploaded document: untrusted data."""

    items: list[dict]
    total: int
    limit: int
    offset: int
    pages: list[dict]


def bbox_frac(box: list[float] | None, page: dict | None) -> list[float] | None:
    """`bbox_pts` as fractions of the unrotated page; null when it cannot be exact (rotated page, no box)."""
    if box is None or page is None or page["rotation"]:
        return None
    w, h = page["width_pts"], page["height_pts"]
    return [box[0] / w, box[1] / h, box[2] / w, box[3] / h]


def locate_elements(data: dict) -> dict[str, dict]:
    """element_id -> {page, bbox_frac} for every element of an elements file."""
    pages = {p["page_number"]: p for p in data["pages"]}
    return {
        e["element_id"]: {
            "page": e["page_number"],
            "bbox_frac": bbox_frac(e["bbox_pts"], pages.get(e["page_number"])),
        }
        for e in data["elements"]
    }


def read_json(session: Session, run_id: str, kind: str) -> dict:
    """Parse the run's artifact file of this kind; 404 when the stage has not written it."""
    get_run(session, run_id)
    row = session.scalar(
        select(Artifact).where(Artifact.run_id == run_id, Artifact.kind == kind)
    )
    if row is None:
        raise ApiError("partition_not_run", "This run has no partition output.", 404)
    return json.loads(artifact_file(row).read_bytes())


def chunk_places(
    session: Session, rows: list
) -> dict[str, tuple[list[str], list[dict]]]:
    """chunk id -> (element ids, element boxes as page fractions) for rows of (id, run_id, source_elements).

    The elements file is read once per run."""
    located = {
        run_id: locate_elements(read_json(session, run_id, "elements_enriched"))
        for run_id in {r.run_id for r in rows if r.source_elements}
    }
    places = {}
    for chunk_id, run_id, refs in rows:
        ids = list(dict.fromkeys(r["element_id"] for r in refs))
        boxes = []
        for i in ids:
            place = located[run_id][i]
            if place["bbox_frac"]:
                x0, y0, x1, y1 = place["bbox_frac"]
                boxes.append(
                    {
                        "element_id": i,
                        "page": place["page"],
                        "x0": x0,
                        "y0": y0,
                        "x1": x1,
                        "y1": y1,
                    }
                )
        places[chunk_id] = (ids, boxes)
    return places


def with_assets(session: Session, elements: list[dict]) -> list[dict]:
    """Replace each element's `asset_ids` by `assets` with the facts a client needs to load them."""
    ids = [i for e in elements for i in e["asset_ids"]]
    rows = {
        r.id: r for r in session.scalars(select(Artifact).where(Artifact.id.in_(ids)))
    }
    return [
        {
            **{k: v for k, v in e.items() if k != "asset_ids"},
            "assets": [
                {
                    "artifact_id": i,
                    "kind": rows[i].kind,
                    "width_px": rows[i].width_px,
                    "height_px": rows[i].height_px,
                    "url": f"/api/v1/artifacts/{i}",
                }
                for i in e["asset_ids"]
                if i in rows
            ],
        }
        for e in elements
    ]


@router.get("/pipeline-runs/{run_id}/elements")
def list_elements(
    run_id: str,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    category: str | None = None,
    modality: Literal["text", "image", "table", "formula"] | None = None,
    page: int | None = None,
) -> ElementPage:
    with session_scope() as session:
        data = read_json(session, run_id, "elements_enriched")
        matching = [
            e
            for e in data["elements"]
            if (category is None or e["category"] == category)
            and (modality is None or e["modality"][modality])
            and (page is None or e["page_number"] == page)
        ]
        shown = matching[offset : offset + limit]
        sizes = {p["page_number"]: p for p in data["pages"]}
        items = [
            {
                **e,
                "bbox_frac": bbox_frac(e["bbox_pts"], sizes.get(e["page_number"])),
                "text": e["text"][:TEXT_PREVIEW_CHARS],
                "text_truncated": len(e["text"]) > TEXT_PREVIEW_CHARS,
            }
            for e in with_assets(session, shown)
        ]
    return ElementPage(
        items=items,
        total=len(matching),
        limit=limit,
        offset=offset,
        pages=data["pages"],
    )


@router.get("/pipeline-runs/{run_id}/elements/{element_id}")
def read_element(run_id: str, element_id: str) -> dict:
    """The enriched element with its full text and the raw Unstructured dict at the same order."""
    with session_scope() as session:
        data = read_json(session, run_id, "elements_enriched")
        element = next(
            (e for e in data["elements"] if e["element_id"] == element_id), None
        )
        if element is None:
            raise ApiError("element_not_found", "No such element in this run.", 404)
        raw = read_json(session, run_id, "raw_partition_json")["elements"]
        page = next(
            (p for p in data["pages"] if p["page_number"] == element["page_number"]),
            None,
        )
        return {
            **with_assets(session, [element])[0],
            "bbox_frac": bbox_frac(element["bbox_pts"], page),
            "raw": raw[element["order"]],
        }
