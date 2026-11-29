from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from pydantic import (
    BaseModel,
    ConfigDict,
    StringConstraints,
    field_validator,
    model_validator,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_session, write_with_retry
from app.errors import ApiError
from app.models import KnowledgeBase, name_key

router = APIRouter(prefix="/knowledge-bases", tags=["knowledge-bases"])

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]
Description = Annotated[str, StringConstraints(max_length=500)]


class KnowledgeBaseIn(BaseModel):
    name: Name
    description: Description | None = None


class KnowledgeBasePatch(BaseModel):
    name: Name | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def _something_to_change(self):
        if not self.model_fields_set:
            raise ValueError("at least one of name, description is required")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        return self


class KnowledgeBaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def _as_utc(cls, value: datetime) -> datetime:
        # SQLite hands back naive datetimes; they were stored as UTC.
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class KnowledgeBasePage(BaseModel):
    items: list[KnowledgeBaseOut]
    total: int
    limit: int
    offset: int


def get_kb_or_404(session: Session, kb_id: str) -> KnowledgeBase:
    kb = session.get(KnowledgeBase, kb_id)
    if kb is None:
        raise ApiError("knowledge_base_not_found", "Knowledge base not found", 404)
    return kb


def _name_taken() -> ApiError:
    return ApiError(
        "knowledge_base_name_taken",
        "A knowledge base with this name already exists",
        409,
    )


def _is_name_conflict(exc: IntegrityError) -> bool:
    # SQLite reports the violated column, not the constraint name.
    return "knowledge_bases.name_key" in str(exc.orig)


@router.get("")
def list_knowledge_bases(
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    q: str = "",
) -> KnowledgeBasePage:
    query = select(KnowledgeBase)
    if q:
        escaped = (
            name_key(q).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        query = query.where(KnowledgeBase.name_key.like(f"%{escaped}%", escape="\\"))
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(
        query.order_by(KnowledgeBase.created_at.desc(), KnowledgeBase.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return KnowledgeBasePage(
        items=[KnowledgeBaseOut.model_validate(r) for r in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.post("", status_code=201)
def create_knowledge_base(body: KnowledgeBaseIn) -> KnowledgeBaseOut:
    now = datetime.now(UTC)

    def insert(session: Session) -> KnowledgeBaseOut:
        kb = KnowledgeBase(
            name=body.name,
            name_key=name_key(body.name),
            description=body.description,
            created_at=now,
            updated_at=now,
        )
        session.add(kb)
        session.flush()
        return KnowledgeBaseOut.model_validate(kb)

    try:
        return write_with_retry(insert)
    except IntegrityError as exc:
        if _is_name_conflict(exc):
            raise _name_taken() from exc
        raise


@router.get("/{kb_id}")
def read_knowledge_base(
    kb_id: str, session: Annotated[Session, Depends(get_session)]
) -> KnowledgeBaseOut:
    return KnowledgeBaseOut.model_validate(get_kb_or_404(session, kb_id))


@router.patch("/{kb_id}")
def update_knowledge_base(kb_id: str, body: KnowledgeBasePatch) -> KnowledgeBaseOut:
    def apply(session: Session) -> KnowledgeBaseOut:
        kb = get_kb_or_404(session, kb_id)
        changes = body.model_dump(exclude_unset=True)
        if "name" in changes:
            kb.name = changes["name"]
            kb.name_key = name_key(kb.name)
        if "description" in changes:
            kb.description = changes["description"]
        kb.updated_at = datetime.now(UTC)
        session.flush()
        return KnowledgeBaseOut.model_validate(kb)

    try:
        return write_with_retry(apply)
    except IntegrityError as exc:
        if _is_name_conflict(exc):
            raise _name_taken() from exc
        raise


@router.delete("/{kb_id}", status_code=204)
def delete_knowledge_base(kb_id: str) -> Response:
    def remove(session: Session) -> None:
        session.delete(get_kb_or_404(session, kb_id))

    write_with_retry(remove)
    return Response(status_code=204)
