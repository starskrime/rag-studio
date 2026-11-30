from datetime import datetime
from typing import Annotated, get_args

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_session, write_with_retry
from app.errors import ApiError
from app.models import ConfigProfile, ConfigVersion, RunSnapshot
from app.pipeline_config import (
    SCHEMA_VERSION,
    ConfigCheck,
    PipelineConfig,
    check_config,
    clone_profile,
    compare_configs,
    create_profile,
    default_config,
    field_meta,
    load_catalog,
    overlay,
    reset_profile,
    save_version,
)
from app.snapshots import Kind, build_snapshot

router = APIRouter(tags=["configuration"])

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]
# Order and titles of the spec 16 groups, as the form shows them.
GROUPS = [
    ("partition", "Partitioning"),
    ("chunking", "Chunking"),
    ("visual_association", "Visual association"),
    ("summarization", "Multimodal summarization"),
    ("embedding", "Embedding"),
    ("vector_index", "Vector index"),
    ("retrieval", "Retrieval"),
    ("generation", "Generation"),
    ("evaluation", "Evaluation"),
    ("pricing", "Pricing"),
]


class ProfileIn(BaseModel):
    name: Name
    effective: dict | None = None


class VersionIn(BaseModel):
    effective: dict
    note: str | None = None
    parent_revision: int


class CloneIn(BaseModel):
    name: Name
    from_revision: int | None = None


class ValidateIn(BaseModel):
    effective: dict


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    profile_id: str
    revision: int
    parent_version_id: str | None
    effective: dict
    hash: str
    schema_version: int
    note: str | None
    created_at: datetime


class ProfileOut(BaseModel):
    id: str
    name: str
    parent_profile_id: str | None
    created_at: datetime
    latest_revision: int
    latest_version_id: str
    latest_hash: str


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class CompareOut(BaseModel):
    changes: list[dict]
    requires_new_index_variant: bool


def not_found(what: str) -> ApiError:
    return ApiError("not_found", f"{what} does not exist.", 404)


def get_profile(session: Session, profile_id: str) -> ConfigProfile:
    profile = session.get(ConfigProfile, profile_id)
    if profile is None:
        raise not_found("The profile")
    return profile


def get_version(session: Session, version_id: str) -> ConfigVersion:
    version = session.get(ConfigVersion, version_id)
    if version is None:
        raise not_found("The version")
    return version


def profile_outs(session: Session, profiles: list[ConfigProfile]) -> list[ProfileOut]:
    """Attach each profile's newest version with one query."""
    newest = (
        select(ConfigVersion.profile_id, func.max(ConfigVersion.revision).label("rev"))
        .where(ConfigVersion.profile_id.in_([p.id for p in profiles]))
        .group_by(ConfigVersion.profile_id)
        .subquery()
    )
    latest = {
        v.profile_id: v
        for v in session.scalars(
            select(ConfigVersion).join(
                newest,
                (ConfigVersion.profile_id == newest.c.profile_id)
                & (ConfigVersion.revision == newest.c.rev),
            )
        )
    }
    return [
        ProfileOut(
            id=p.id,
            name=p.name,
            parent_profile_id=p.parent_profile_id,
            created_at=p.created_at,
            latest_revision=latest[p.id].revision,
            latest_version_id=latest[p.id].id,
            latest_hash=latest[p.id].hash,
        )
        for p in profiles
    ]


@router.get("/config-schema")
def read_schema(session: Annotated[Session, Depends(get_session)]) -> dict:
    meta = field_meta()
    strategies = get_args(PipelineConfig.model_fields["chunking"].annotation)
    ui_fields = [
        {
            "path": path,
            **m,
            # Chunking fields exist only for some strategies; the form shows a field for these.
            **(
                {
                    "variants": [
                        v.model_fields["strategy"].default
                        for v in strategies
                        if m["name"] in v.model_fields
                    ]
                }
                if m["group"] == "chunking"
                else {}
            ),
        }
        for path, m in meta.items()
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "json_schema": PipelineConfig.model_json_schema(),
        "groups": [
            {"key": key, "title": title, "order": i}
            for i, (key, title) in enumerate(GROUPS)
        ],
        "ui_fields": ui_fields,
        "defaults": default_config(session),
        # A strategy switch starts from that strategy's own defaults (overlap, for one, differs).
        "chunking_defaults": {
            v.model_fields["strategy"].default: v().model_dump() for v in strategies
        },
        "index_affecting_paths": [
            p for p, m in meta.items() if m["requires_new_index_variant"]
        ],
        "model_catalog": list(load_catalog().values()),
    }


@router.get("/config-profiles")
def list_profiles(
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ProfileOut]:
    total = session.scalar(select(func.count()).select_from(ConfigProfile))
    rows = session.scalars(
        select(ConfigProfile)
        .order_by(ConfigProfile.created_at, ConfigProfile.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return Page(
        items=profile_outs(session, list(rows)) if rows else [],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.post("/config-profiles", status_code=201)
def create(body: ProfileIn) -> ProfileOut:
    def insert(session: Session) -> ProfileOut:
        version = create_profile(session, body.name, body.effective)
        return profile_outs(session, [get_profile(session, version.profile_id)])[0]

    return write_with_retry(insert)


@router.get("/config-profiles/{profile_id}")
def read_profile(
    profile_id: str, session: Annotated[Session, Depends(get_session)]
) -> ProfileOut:
    return profile_outs(session, [get_profile(session, profile_id)])[0]


@router.get("/config-profiles/{profile_id}/versions")
def list_versions(
    profile_id: str,
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[VersionOut]:
    get_profile(session, profile_id)
    query = select(ConfigVersion).where(ConfigVersion.profile_id == profile_id)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(
        query.order_by(ConfigVersion.revision.desc()).limit(limit).offset(offset)
    ).all()
    return Page(
        items=[VersionOut.model_validate(v) for v in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.post("/config-profiles/{profile_id}/versions")
def create_version(profile_id: str, body: VersionIn, response: Response) -> VersionOut:
    def insert(session: Session) -> tuple[VersionOut, bool]:
        version, created = save_version(
            session,
            profile_id,
            effective=body.effective,
            note=body.note,
            parent_revision=body.parent_revision,
        )
        return VersionOut.model_validate(version), created

    out, created = write_with_retry(insert)
    response.status_code = 201 if created else 200
    return out


# Declared before /config-versions/{version_id}: a path parameter would otherwise match "compare".
@router.get("/config-versions/compare")
def compare(
    a: str, b: str, session: Annotated[Session, Depends(get_session)]
) -> CompareOut:
    return CompareOut(
        **compare_configs(
            get_version(session, a).effective, get_version(session, b).effective
        )
    )


@router.get("/config-versions/{version_id}")
def read_version(
    version_id: str, session: Annotated[Session, Depends(get_session)]
) -> VersionOut:
    return VersionOut.model_validate(get_version(session, version_id))


@router.post("/config-profiles/{profile_id}/clone", status_code=201)
def clone(profile_id: str, body: CloneIn) -> ProfileOut:
    def insert(session: Session) -> ProfileOut:
        version = clone_profile(session, profile_id, body.name, body.from_revision)
        return profile_outs(session, [get_profile(session, version.profile_id)])[0]

    return write_with_retry(insert)


@router.post("/config-profiles/{profile_id}/reset")
def reset(profile_id: str, response: Response) -> VersionOut:
    def apply(session: Session) -> tuple[VersionOut, bool]:
        version, created = reset_profile(session, profile_id)
        return VersionOut.model_validate(version), created

    out, created = write_with_retry(apply)
    response.status_code = 201 if created else 200
    return out


@router.post("/config/validate")
def validate(
    body: ValidateIn, session: Annotated[Session, Depends(get_session)]
) -> ConfigCheck:
    return check_config(session, overlay(default_config(session), body.effective))


class PreviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Kind
    config_version_id: str
    prompt_version_ids: dict[str, str] | None = None
    document_version_id: str | None = None


@router.post("/snapshots/preview")
def preview_snapshot(
    body: PreviewIn, session: Annotated[Session, Depends(get_session)]
) -> dict:
    canonical, digest = build_snapshot(session, **body.model_dump())
    return {
        "canonical": canonical,
        "hash": digest,
        "index_variant_key": canonical.get("index_variant_key"),
    }


@router.get("/snapshots/{snapshot_id}")
def read_snapshot(
    snapshot_id: str, session: Annotated[Session, Depends(get_session)]
) -> dict:
    snapshot = session.get(RunSnapshot, snapshot_id)
    if snapshot is None:
        raise not_found("The snapshot")
    return {
        "id": snapshot.id,
        "kind": snapshot.kind,
        "canonical": snapshot.canonical,
        "hash": snapshot.hash,
        "created_at": snapshot.created_at,
    }
