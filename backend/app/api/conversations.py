import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import chat
from app.api.knowledge_bases import get_kb_or_404
from app.api.sse import tail_events
from app.config import get_settings
from app.db import get_session, session_scope, write_with_retry
from app.errors import ApiError
from app.models import Conversation, KbChatSelection, Message, MessageEvent
from app.retrieval.search import resolve_variant

router = APIRouter(tags=["chat"])

MESSAGE_TERMINAL = ("completed", "failed", "interrupted")
Title = Annotated[str, Field(min_length=1, max_length=120)]


class ConversationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Title | None = None
    index_variant_id: str | None = None


class ConversationPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Title


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: Annotated[str, Field(min_length=1)]
    idempotency_key: uuid.UUID
    config_version_id: str | None = None
    answer_prompt_version_id: str | None = None
    query_rewrite_prompt_version_id: str | None = None

    @field_validator("content")
    @classmethod
    def within_limit(cls, value: str) -> str:
        if len(value) > get_settings().chat_max_message_chars:
            raise ValueError("content is too long")
        return value


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    knowledge_base_id: str
    index_variant_id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationSummary(ConversationOut):
    message_count: int
    last_snippet: str | None


class ConversationPage(BaseModel):
    items: list[ConversationSummary]
    total: int
    limit: int
    offset: int


class MessageList(BaseModel):
    conversation: ConversationOut
    items: list[dict]


def get_conversation_or_404(session: Session, conversation_id: str) -> Conversation:
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        raise ApiError("conversation_not_found", "No such conversation.", 404)
    return conversation


def get_assistant_or_404(
    session: Session, conversation_id: str, message_id: str
) -> Message:
    message = session.get(Message, message_id)
    if (
        message is None
        or message.conversation_id != conversation_id
        or message.role != "assistant"
    ):
        raise ApiError("message_not_found", "No such message.", 404)
    return message


@router.get("/knowledge-bases/{kb_id}/conversations")
def list_conversations(
    kb_id: str,
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationPage:
    get_kb_or_404(session, kb_id)
    of_this = Message.conversation_id == Conversation.id
    rows = session.execute(
        select(
            Conversation,
            select(func.count()).where(of_this).scalar_subquery(),
            select(func.substr(Message.content, 1, 120))
            .where(of_this)
            .order_by(Message.created_at.desc())
            .limit(1)
            .scalar_subquery(),
        )
        .where(Conversation.knowledge_base_id == kb_id)
        .order_by(Conversation.updated_at.desc(), Conversation.id)
        .limit(limit)
        .offset(offset)
    ).all()
    total = session.scalar(
        select(func.count()).where(Conversation.knowledge_base_id == kb_id)
    )
    return ConversationPage(
        items=[
            ConversationSummary(
                **ConversationOut.model_validate(c).model_dump(),
                message_count=count,
                last_snippet=snippet,
            )
            for c, count, snippet in rows
        ],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.post("/knowledge-bases/{kb_id}/conversations", status_code=201)
def create_conversation(kb_id: str, body: ConversationIn) -> ConversationOut:
    def create(s: Session) -> Conversation:
        get_kb_or_404(s, kb_id)
        variant_id = body.index_variant_id or s.scalar(
            select(KbChatSelection.index_variant_id).where(
                KbChatSelection.knowledge_base_id == kb_id
            )
        )
        if variant_id is None:
            raise ApiError(
                "no_chat_variant",
                "This knowledge base has no chat index selected.",
                409,
            )
        variant = resolve_variant(s, kb_id, variant_id)
        if variant.status != "ready":
            raise ApiError("index_unavailable", "The index is not ready.", 409)
        now = datetime.now(UTC)
        conversation = Conversation(
            knowledge_base_id=kb_id,
            index_variant_id=variant.id,
            title=body.title or chat.DEFAULT_TITLE,
            created_at=now,
            updated_at=now,
        )
        s.add(conversation)
        s.flush()
        return ConversationOut.model_validate(conversation)

    return write_with_retry(create)


@router.patch("/conversations/{conversation_id}")
def rename_conversation(
    conversation_id: str, body: ConversationPatch
) -> ConversationOut:
    def rename(s: Session) -> ConversationOut:
        conversation = get_conversation_or_404(s, conversation_id)
        conversation.title = body.title
        conversation.updated_at = datetime.now(UTC)
        s.flush()
        return ConversationOut.model_validate(conversation)

    return write_with_retry(rename)


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: str) -> Response:
    await chat.delete_conversation(conversation_id)
    return Response(status_code=204)


@router.get("/conversations/{conversation_id}/messages")
def list_messages(
    conversation_id: str,
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> MessageList:
    conversation = get_conversation_or_404(session, conversation_id)
    messages = session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at, Message.id)
        .limit(limit)
    )
    return MessageList(
        conversation=ConversationOut.model_validate(conversation),
        items=[chat.message_out(session, m) for m in messages],
    )


def accepted(user_id: str | None, assistant_id: str) -> dict:
    with session_scope() as s:
        out = {"assistant_message": chat.message_out(s, s.get(Message, assistant_id))}
        if user_id:
            out["user_message"] = chat.message_out(s, s.get(Message, user_id))
        return out


@router.post("/conversations/{conversation_id}/messages", status_code=202)
async def post_message(
    conversation_id: str, body: MessageIn, response: Response
) -> dict:
    user, assistant, replayed = await asyncio.to_thread(
        chat.start_message, conversation_id, body.model_dump()
    )
    if replayed:
        response.status_code = 200
    else:
        chat.launch(assistant.id)
    return await asyncio.to_thread(accepted, user.id, assistant.id)


@router.post(
    "/conversations/{conversation_id}/messages/{message_id}/retry", status_code=202
)
async def retry_message(conversation_id: str, message_id: str) -> dict:
    assistant = await asyncio.to_thread(chat.retry_message, conversation_id, message_id)
    chat.launch(assistant.id)
    return await asyncio.to_thread(accepted, None, assistant.id)


def read_status(message_id: str) -> str:
    """A deleted message reads as terminal, so an open stream closes instead of failing."""
    with session_scope() as session:
        message = session.get(Message, message_id)
        return message.status if message else "completed"


def read_events(message_id: str, after: int) -> list[MessageEvent]:
    with session_scope() as session:
        return list(
            session.scalars(
                select(MessageEvent)
                .where(
                    MessageEvent.message_id == message_id, MessageEvent.sequence > after
                )
                .order_by(MessageEvent.sequence)
                .limit(200)
            )
        )


def existing_message(
    conversation_id: str,
    message_id: str,
    session: Annotated[Session, Depends(get_session)],
) -> str:
    """Refuse an unknown message before the stream starts: headers are sent with the first event."""
    get_assistant_or_404(session, conversation_id, message_id)
    return message_id


@router.get(
    "/conversations/{conversation_id}/messages/{message_id}/events",
    response_class=EventSourceResponse,
)
async def stream_message_events(
    message_id: Annotated[str, Depends(existing_message)],
    last_event_id: Annotated[int | None, Header(ge=0)] = None,
) -> AsyncIterator[ServerSentEvent]:
    async for event in tail_events(
        lambda: read_status(message_id),
        lambda after: read_events(message_id, after),
        MESSAGE_TERMINAL,
        last_event_id or 0,
        get_settings().chat_delta_flush_ms / 1000,
    ):
        yield event
