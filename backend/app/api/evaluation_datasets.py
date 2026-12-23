from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.documents import CappedRoute
from app.api.prompts import Page
from app.config import get_settings
from app.db import get_session, session_scope, write_with_retry
from app.errors import ApiError
from app.evaluation.datasets import (
    Rubric,
    Strict,
    case_counts,
    content_hash,
    create_dataset,
    diff_versions,
    get_dataset,
    latest_version,
    parse_csv,
    parse_json,
    save_version,
    validate_cases,
    version_detail,
)
from app.models import DatasetVersion, EvaluationDataset

router = APIRouter(tags=["evaluation-datasets"], route_class=CappedRoute)

# Bundled datasets, like app/model_catalog.json: data files inside the package (the image copies only app/).
SEEDS = {
    "transformer-v1": Path(__file__).parents[1] / "evaluation" / "transformer-v1.json"
}


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    created_at: datetime
    archived_at: datetime | None


class VersionOut(BaseModel):
    """A version summary; `include=cases` adds the content."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str
    revision: int
    parent_version_id: str | None
    content_hash: str
    note: str
    created_at: datetime
    case_count: int = 0
    answerable_count: int = 0
    source_manifest: list | None = None
    rubric: dict | None = None
    cases: list | None = None


class DatasetListItem(DatasetOut):
    latest_version: VersionOut | None


class Created(BaseModel):
    dataset: DatasetOut
    version: VersionOut | None
    created: bool = True  # False: the import matched an existing revision


class DryRunOut(BaseModel):
    valid: bool
    case_count: int
    errors: list[dict]
    preview: list[dict]
    identical_to_revision: int | None


class Content(Strict):
    source_manifest: list[dict] = Field(default_factory=list)
    rubric: Rubric = Field(default_factory=Rubric)
    note: str = ""


class DatasetIn(Content):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    description: str = ""
    cases: list[dict] | None = None


class VersionIn(Content):
    parent_version_id: str | None
    cases: list[dict]


def version_outs(session: Session, versions: list[DatasetVersion]) -> list[VersionOut]:
    counts = case_counts(session, [v.id for v in versions])
    return [
        VersionOut.model_validate(v).model_copy(
            update={
                "case_count": counts.get(v.id, (0, 0))[0],
                "answerable_count": counts.get(v.id, (0, 0))[1],
            }
        )
        for v in versions
    ]


def validated(cases: list[dict], manifest: list[dict]):
    typed, entries, issues = validate_cases(cases, manifest)
    if issues:
        raise ApiError(
            "invalid_cases",
            "The cases are invalid.",
            422,
            [
                i.model_dump(include={"path", "case_id", "code", "message"})
                for i in issues
            ],
        )
    return typed, entries


def get_version(session: Session, dataset_id: str, version_id: str) -> DatasetVersion:
    version = session.get(DatasetVersion, version_id)
    if version is None or version.dataset_id != dataset_id:
        raise ApiError("version_not_found", "No such dataset version.", 404)
    return version


@router.get("/evaluation-datasets")
def list_datasets(
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    include_archived: bool = False,
) -> Page[DatasetListItem]:
    stmt = select(EvaluationDataset)
    if not include_archived:
        stmt = stmt.where(EvaluationDataset.archived_at.is_(None))
    total = session.scalar(select(func.count()).select_from(stmt.subquery()))
    datasets = session.scalars(
        stmt.order_by(EvaluationDataset.created_at.desc(), EvaluationDataset.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    latest = {d.id: latest_version(session, d.id) for d in datasets}
    outs = {
        v.dataset_id: v
        for v in version_outs(session, [v for v in latest.values() if v])
    }
    return Page(
        items=[
            DatasetListItem.model_validate(
                {
                    **DatasetOut.model_validate(d).model_dump(),
                    "latest_version": outs.get(d.id),
                }
            )
            for d in datasets
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/evaluation-datasets", status_code=201)
def create(body: DatasetIn) -> Created:
    version = None
    if body.cases is not None:
        cases, manifest = validated(body.cases, body.source_manifest)
        version = {
            "cases": cases,
            "manifest": manifest,
            "rubric": body.rubric,
            "note": body.note,
        }

    def insert(session: Session) -> Created:
        dataset, saved = create_dataset(session, body.name, body.description, version)
        return Created(
            dataset=DatasetOut.model_validate(dataset),
            version=version_outs(session, [saved])[0] if saved else None,
        )

    return write_with_retry(insert)


# Declared before the /{dataset_id} routes so "import" is never read as an id.
@router.post("/evaluation-datasets/import")
def import_dataset(
    response: Response,
    file: UploadFile | None = None,
    format: Annotated[Literal["json", "csv"] | None, Form()] = None,
    dataset_id: Annotated[str | None, Form()] = None,
    name: Annotated[str | None, Form()] = None,
    note: Annotated[str, Form()] = "",
    dry_run: Annotated[bool, Form()] = False,
    seed: Annotated[str | None, Form()] = None,
) -> DryRunOut | Created:
    cap = get_settings().dataset_import_max_bytes
    if seed is not None:
        if seed not in SEEDS:
            raise ApiError("unknown_seed", f"No bundled dataset {seed}.", 404)
        raw, format = SEEDS[seed].read_bytes(), "json"
    elif file is None or format is None:
        raise ApiError(
            "invalid_import", "Send a file and its format (json or csv).", 422
        )
    else:
        raw = file.file.read(cap + 1)
        if len(raw) > cap:
            raise ApiError(
                "import_too_large", f"The file exceeds {cap} bytes.", 413, {"max": cap}
            )

    meta = parse_json(raw) if format == "json" else {"rubric": {}}
    name = name or meta.get("name")

    with session_scope() as session:
        target = (
            get_dataset(session, dataset_id)
            if dataset_id
            else session.scalar(
                select(EvaluationDataset).where(EvaluationDataset.name == name)
            )
            if seed
            else None
        )
        latest = latest_version(session, target.id) if target else None
        if format == "csv":
            rubric = latest.rubric if latest else {}
            raw_cases, cases, entries, issues = parse_csv(
                raw, latest.source_manifest if latest else None
            )
        else:
            rubric, raw_cases = meta["rubric"], meta["cases"]
            cases, entries, issues = validate_cases(raw_cases, meta["source_manifest"])
        errors = [
            {
                "row": i.row,
                "field": i.field or i.path,
                "code": i.code,
                "message": i.message,
            }
            for i in issues
        ]
        try:
            rubric = Rubric.model_validate(rubric)
        except ValidationError as error:
            msg = error.errors()[0]["msg"]
            errors.append(
                {
                    "row": None,
                    "field": "rubric",
                    "code": "rubric_invalid",
                    "message": msg,
                }
            )
        if dry_run:
            same = (
                None
                if errors or target is None
                else session.scalar(
                    select(DatasetVersion.revision).where(
                        DatasetVersion.dataset_id == target.id,
                        DatasetVersion.content_hash
                        == content_hash(cases, entries, rubric),
                    )
                )
            )
            return DryRunOut(
                valid=not errors,
                case_count=len(raw_cases),
                errors=errors,
                preview=[c.model_dump(mode="json") for c in cases[:5]],
                identical_to_revision=same,
            )

    if errors:
        raise ApiError(
            "invalid_import", "The import has errors; nothing was saved.", 422, errors
        )
    if target is None and not name:
        raise ApiError("name_required", "A new dataset needs a name.", 422)
    payload = {"cases": cases, "manifest": entries, "rubric": rubric, "note": note}

    def write(session: Session) -> Created:
        if target is None:
            dataset, version = create_dataset(
                session, name, meta.get("description", ""), payload
            )
            created = True
        else:
            dataset = target
            parent = latest_version(session, target.id)
            version, created = save_version(
                session,
                target.id,
                parent_version_id=parent.id if parent else None,
                **payload,
            )
        response.status_code = 201 if created else 200
        return Created(
            dataset=DatasetOut.model_validate(dataset),
            version=version_outs(session, [version])[0],
            created=created,
        )

    return write_with_retry(write)


@router.get("/evaluation-datasets/{dataset_id}")
def read_dataset(
    dataset_id: str, session: Annotated[Session, Depends(get_session)]
) -> DatasetOut:
    return DatasetOut.model_validate(get_dataset(session, dataset_id))


@router.post("/evaluation-datasets/{dataset_id}/archive")
def archive(dataset_id: str) -> DatasetOut:
    def mark(session: Session) -> DatasetOut:
        dataset = get_dataset(session, dataset_id)
        dataset.archived_at = dataset.archived_at or datetime.now(UTC)
        return DatasetOut.model_validate(dataset)

    return write_with_retry(mark)


@router.get(
    "/evaluation-datasets/{dataset_id}/versions", response_model_exclude_none=True
)
def list_versions(
    dataset_id: str,
    session: Annotated[Session, Depends(get_session)],
    include: Literal["cases"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[VersionOut]:
    get_dataset(session, dataset_id)
    limit = min(limit, 20) if include else limit
    where = DatasetVersion.dataset_id == dataset_id
    versions = session.scalars(
        select(DatasetVersion)
        .where(where)
        .order_by(DatasetVersion.revision.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = version_outs(session, list(versions))
    if include:
        details = [version_detail(session, v) for v in versions]
        items = [
            o.model_copy(
                update={k: d[k] for k in ("cases", "source_manifest", "rubric")}
            )
            for o, d in zip(items, details, strict=True)
        ]
    total = session.scalar(
        select(func.count()).select_from(DatasetVersion).where(where)
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.post("/evaluation-datasets/{dataset_id}/versions")
def add_version(dataset_id: str, body: VersionIn, response: Response) -> VersionOut:
    cases, manifest = validated(body.cases, body.source_manifest)

    def insert(session: Session) -> tuple[VersionOut, bool]:
        version, created = save_version(
            session,
            dataset_id,
            parent_version_id=body.parent_version_id,
            cases=cases,
            manifest=manifest,
            rubric=body.rubric,
            note=body.note,
        )
        return version_outs(session, [version])[0], created

    out, created = write_with_retry(insert)
    response.status_code = 201 if created else 200
    return out


@router.get("/evaluation-datasets/{dataset_id}/versions/{version_id}")
def read_version(
    dataset_id: str, version_id: str, session: Annotated[Session, Depends(get_session)]
) -> dict:
    return version_detail(session, get_version(session, dataset_id, version_id))


@router.get("/evaluation-datasets/{dataset_id}/versions/{version_id}/diff")
def diff(
    dataset_id: str,
    version_id: str,
    against: str,
    session: Annotated[Session, Depends(get_session)],
) -> dict:
    new = version_detail(session, get_version(session, dataset_id, version_id))
    old = version_detail(session, get_version(session, dataset_id, against))

    def positioned(version: dict) -> list[dict]:
        return [c | {"position": i} for i, c in enumerate(version["cases"])]

    return diff_versions(positioned(old), positioned(new)) | {
        "manifest_changed": new["source_manifest"] != old["source_manifest"],
        "rubric_changed": new["rubric"] != old["rubric"],
    }
