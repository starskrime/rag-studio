from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from pydantic import (
    BaseModel,
    ConfigDict,
    StringConstraints,
    model_validator,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_session, like_contains, session_scope, write_with_retry
from app.errors import ApiError
from app.models import Document, KnowledgeBase, name_key
from app.storage import remove_documents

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
    document_count: int
    created_at: datetime
    updated_at: datetime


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


def _save(fn: Callable[[Session], KnowledgeBaseOut]) -> KnowledgeBaseOut:
    """write_with_retry, answering a name collision with 409."""
    try:
        return write_with_retry(fn)
    except IntegrityError as exc:
        # SQLite reports the violated column, not the constraint name.
        if "knowledge_bases.name_key" not in str(exc.orig):
            raise
        raise ApiError(
            "knowledge_base_name_taken",
            "A knowledge base with this name already exists",
            409,
        ) from exc


@router.get("")
def list_knowledge_bases(
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    q: Annotated[str, Query(max_length=80)] = "",
) -> KnowledgeBasePage:
    query = select(KnowledgeBase)
    if q:
        query = query.where(like_contains(KnowledgeBase.name_key, name_key(q)))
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

    return _save(insert)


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

    return _save(apply)


@router.delete("/{kb_id}", status_code=204)
def delete_knowledge_base(kb_id: str) -> Response:
    def remove(session: Session) -> None:
        session.delete(get_kb_or_404(session, kb_id))

    with session_scope() as session:
        file_paths = list(
            session.scalars(
                select(Document.file_path).where(Document.knowledge_base_id == kb_id)
            )
        )
    remove_documents(kb_id, file_paths, lambda: write_with_retry(remove))
    return Response(status_code=204)
