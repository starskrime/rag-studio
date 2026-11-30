from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_session, write_with_retry
from app.errors import ApiError
from app.models import Prompt, PromptDefault, PromptVersion
from app.prompts import (
    PURPOSES,
    Issue,
    PromptError,
    PromptNotFound,
    archive_prompt,
    create_prompt,
    latest_version,
    preview,
    save_version,
    set_default,
)

CONFLICTS = {
    "prompt_name_taken",
    "unchanged_template",
    "prompt_archived",
    "prompt_is_default",
    "revision_conflict",
}


class PromptRoute(APIRoute):
    """Answer the store's PromptError and PromptNotFound in the API error envelope."""

    def get_route_handler(self) -> Callable:
        handler = super().get_route_handler()

        async def convert(request: Request) -> Response:
            try:
                return await handler(request)
            except PromptNotFound as exc:
                raise ApiError("not_found", "Prompt or version not found", 404) from exc
            except PromptError as exc:
                raise ApiError(
                    exc.code,
                    exc.message,
                    409 if exc.code in CONFLICTS else 422,
                    [issue.model_dump() for issue in exc.details]
                    if exc.details
                    else None,
                ) from exc

        return convert


router = APIRouter(tags=["prompts"], route_class=PromptRoute)

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]
Description = Annotated[str, StringConstraints(max_length=500)]


class PromptTemplate(BaseModel):
    system: str
    user: str


class PromptIn(BaseModel):
    purpose: str
    name: Name
    description: Description | None = None
    template: PromptTemplate | None = None


class VersionIn(BaseModel):
    template: PromptTemplate | None = None
    restore_from_version_id: str | None = None
    parent_id: str | None = None
    note: str | None = None
    expected_latest_id: str | None = None


class CloneIn(BaseModel):
    name: Name
    version_id: str | None = None


class PreviewIn(BaseModel):
    purpose: str | None = None
    template: PromptTemplate | None = None
    prompt_version_id: str | None = None
    variables: dict[str, str] | None = None

    @model_validator(mode="after")
    def _one_form(self):
        draft = self.purpose is not None and self.template is not None
        stored = self.prompt_version_id is not None
        if draft == stored or (stored and (self.purpose or self.template)):
            raise ValueError("send either purpose and template, or prompt_version_id")
        return self


class DefaultIn(BaseModel):
    prompt_version_id: str


class VariableOut(BaseModel):
    name: str
    description: str
    required: bool
    untrusted: bool


class PurposeOut(BaseModel):
    purpose: str
    label: str
    description: str
    variables: list[VariableOut]


class VersionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    revision: int
    content_hash: str
    created_at: datetime
    note: str | None


class VersionOut(VersionSummary):
    prompt_id: str
    parent_id: str | None
    template: PromptTemplate
    variable_schema: list[dict]


class PromptOut(BaseModel):
    id: str
    purpose: str
    name: str
    description: str | None
    archived_at: datetime | None
    created_at: datetime
    latest_version: VersionSummary
    default_version_id: str | None


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class DefaultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    purpose: str
    prompt_version_id: str
    updated_at: datetime


class TokenEstimate(BaseModel):
    system: int
    user: int
    total: int
    encoding: str
    approximate: bool


class PreviewOut(BaseModel):
    valid: bool
    errors: list[Issue]
    rendered: PromptTemplate | None
    fixed_boundary: str
    variables: list[dict]
    sample_values_used: list[str]
    token_estimate: TokenEstimate | None
    token_estimate_unavailable_reason: str | None


def known_purpose(purpose: str) -> str:
    if purpose not in PURPOSES:
        raise ApiError("unknown_purpose", f"Unknown purpose {purpose}", 422)
    return purpose


def prompt_outs(session: Session, prompts: list[Prompt]) -> list[PromptOut]:
    """Attach each prompt's latest version and default pointer with two queries."""
    ids = [p.id for p in prompts]
    newest = (
        select(PromptVersion.prompt_id, func.max(PromptVersion.revision).label("rev"))
        .where(PromptVersion.prompt_id.in_(ids))
        .group_by(PromptVersion.prompt_id)
        .subquery()
    )
    latest = {
        v.prompt_id: v
        for v in session.scalars(
            select(PromptVersion).join(
                newest,
                (PromptVersion.prompt_id == newest.c.prompt_id)
                & (PromptVersion.revision == newest.c.rev),
            )
        )
    }
    defaults = dict(
        session.execute(
            select(PromptVersion.prompt_id, PromptDefault.prompt_version_id)
            .join(PromptDefault, PromptDefault.prompt_version_id == PromptVersion.id)
            .where(PromptVersion.prompt_id.in_(ids))
        ).all()
    )
    return [
        PromptOut(
            id=p.id,
            purpose=p.purpose,
            name=p.name,
            description=p.description,
            archived_at=p.archived_at,
            created_at=p.created_at,
            latest_version=VersionSummary.model_validate(latest[p.id]),
            default_version_id=defaults.get(p.id),
        )
        for p in prompts
    ]


def get_prompt(session: Session, prompt_id: str) -> Prompt:
    prompt = session.get(Prompt, prompt_id)
    if prompt is None:
        raise PromptNotFound(prompt_id)
    return prompt


@router.get("/prompt-purposes")
def list_purposes() -> list[PurposeOut]:
    return [
        PurposeOut(
            purpose=key,
            label=d.label,
            description=d.description,
            variables=[VariableOut(**vars(v)) for v in d.variables],
        )
        for key, d in PURPOSES.items()
    ]


@router.get("/prompts")
def list_prompts(
    session: Annotated[Session, Depends(get_session)],
    purpose: Annotated[str | None, Query()] = None,
    include_archived: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[PromptOut]:
    query = select(Prompt)
    if purpose is not None:
        query = query.where(Prompt.purpose == known_purpose(purpose))
    if not include_archived:
        query = query.where(Prompt.archived_at.is_(None))
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(
        query.order_by(Prompt.purpose, Prompt.created_at, Prompt.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return Page(
        items=prompt_outs(session, list(rows)),
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.post("/prompts", status_code=201)
def create(body: PromptIn) -> PromptOut:
    def insert(session: Session) -> PromptOut:
        prompt = create_prompt(
            session,
            purpose=known_purpose(body.purpose),
            name=body.name,
            description=body.description,
            template=body.template.model_dump() if body.template else None,
        )
        return prompt_outs(session, [prompt])[0]

    return write_with_retry(insert)


# Declared before /prompts/{prompt_id}: a path parameter would otherwise match "preview".
@router.post("/prompts/preview")
def preview_prompt(
    body: PreviewIn, session: Annotated[Session, Depends(get_session)]
) -> PreviewOut:
    if body.prompt_version_id is None:
        result = preview(
            known_purpose(body.purpose), body.template.model_dump(), body.variables
        )
    else:
        version = session.get(PromptVersion, body.prompt_version_id)
        if version is None:
            raise PromptNotFound(body.prompt_version_id)
        result = preview(
            get_prompt(session, version.prompt_id).purpose,
            version.template,
            body.variables,
            version.variable_schema,
        )
    return PreviewOut.model_validate(result)


@router.get("/prompts/{prompt_id}")
def read_prompt(
    prompt_id: str, session: Annotated[Session, Depends(get_session)]
) -> PromptOut:
    return prompt_outs(session, [get_prompt(session, prompt_id)])[0]


@router.get("/prompts/{prompt_id}/versions")
def list_versions(
    prompt_id: str,
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[VersionOut]:
    get_prompt(session, prompt_id)
    query = select(PromptVersion).where(PromptVersion.prompt_id == prompt_id)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(
        query.order_by(PromptVersion.revision.desc()).limit(limit).offset(offset)
    ).all()
    return Page(
        items=[VersionOut.model_validate(v) for v in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.post("/prompts/{prompt_id}/versions", status_code=201)
def create_version(prompt_id: str, body: VersionIn) -> VersionOut:
    def insert(session: Session) -> VersionOut:
        version = save_version(
            session,
            prompt_id,
            template=body.template.model_dump() if body.template else None,
            restore_from_version_id=body.restore_from_version_id,
            parent_id=body.parent_id,
            note=body.note,
            expected_latest_id=body.expected_latest_id,
        )
        return VersionOut.model_validate(version)

    return write_with_retry(insert)


@router.get("/prompt-versions/{version_id}")
def read_version(
    version_id: str, session: Annotated[Session, Depends(get_session)]
) -> VersionOut:
    version = session.get(PromptVersion, version_id)
    if version is None:
        raise PromptNotFound(version_id)
    return VersionOut.model_validate(version)


@router.post("/prompts/{prompt_id}/clone", status_code=201)
def clone(prompt_id: str, body: CloneIn) -> PromptOut:
    def insert(session: Session) -> PromptOut:
        source = get_prompt(session, prompt_id)
        version = (
            session.get(PromptVersion, body.version_id)
            if body.version_id
            else latest_version(session, prompt_id)
        )
        if version is None or version.prompt_id != prompt_id:
            raise PromptNotFound(body.version_id)
        prompt = create_prompt(
            session,
            purpose=source.purpose,
            name=body.name,
            description=source.description,
            template=version.template,
            source_version=version,
        )
        return prompt_outs(session, [prompt])[0]

    return write_with_retry(insert)


@router.post("/prompts/{prompt_id}/archive")
def archive(prompt_id: str) -> PromptOut:
    def apply(session: Session) -> PromptOut:
        return prompt_outs(session, [archive_prompt(session, prompt_id)])[0]

    return write_with_retry(apply)


@router.get("/prompt-defaults")
def list_defaults(
    session: Annotated[Session, Depends(get_session)],
) -> list[DefaultOut]:
    rows = session.scalars(select(PromptDefault).order_by(PromptDefault.purpose))
    return [DefaultOut.model_validate(d) for d in rows]


@router.put("/prompt-defaults/{purpose}")
def put_default(purpose: str, body: DefaultIn) -> DefaultOut:
    def apply(session: Session) -> DefaultOut:
        default = set_default(session, known_purpose(purpose), body.prompt_version_id)
        return DefaultOut.model_validate(default)

    return write_with_retry(apply)
