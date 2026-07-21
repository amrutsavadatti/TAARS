"""Owner-facing conversation transcript endpoints."""

from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.database import get_db
from backend.models import Conversation, Message
from backend.owner import configured_owner_id

router = APIRouter(tags=["conversations"])
ANSWER_STATUSES = ("SUPPORTED", "PARTIAL", "UNANSWERABLE")


class ConversationEvidenceResponse(BaseModel):
    source_type: str
    source_id: str
    title: str
    quote: str


class ConversationMessageResponse(BaseModel):
    id: str
    role: str
    content: str
    answer_status: str | None
    profile_snapshot_version: int | None
    knowledge_backend: str | None
    knowledge_backend_version: str | None
    unsupported_questions: list[str]
    created_at: str
    evidence: list[ConversationEvidenceResponse]


class ConversationSummaryResponse(BaseModel):
    id: str
    session_id: str
    date: str
    started_at: str
    ended_at: str | None
    message_count: int
    latest_question: str | None
    latest_answer: str | None
    answer_status_counts: dict[str, int]
    evidence_source_ids: list[str]
    evidence_titles: list[str]


class ConversationListResponse(BaseModel):
    total: int
    conversations: list[ConversationSummaryResponse]


class ConversationDetailResponse(ConversationSummaryResponse):
    messages: list[ConversationMessageResponse]


def _validate_api_key(api_key: str | None) -> None:
    if not api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header.")


def _message_response(message: Message) -> ConversationMessageResponse:
    answer_metadata = message.answer_metadata or {}
    return ConversationMessageResponse(
        id=message.id,
        role=message.role,
        content=message.content,
        answer_status=message.answer_status,
        profile_snapshot_version=message.profile_snapshot_version,
        knowledge_backend=message.knowledge_backend,
        knowledge_backend_version=message.knowledge_backend_version,
        unsupported_questions=list(answer_metadata.get("unsupported_questions", [])),
        created_at=message.created_at.isoformat(),
        evidence=[
            ConversationEvidenceResponse(
                source_type=evidence.source_type,
                source_id=evidence.source_id,
                title=evidence.title,
                quote=evidence.quote,
            )
            for evidence in message.evidence
        ],
    )


def _summary_response(conversation: Conversation) -> ConversationSummaryResponse:
    messages = list(conversation.messages)
    latest_question = next((message.content for message in reversed(messages) if message.role == "user"), None)
    latest_answer = next((message.content for message in reversed(messages) if message.role == "assistant"), None)
    status_counts = Counter(
        message.answer_status
        for message in messages
        if message.role == "assistant" and message.answer_status in ANSWER_STATUSES
    )
    evidence = [
        evidence
        for message in messages
        if message.role == "assistant"
        for evidence in message.evidence
    ]
    return ConversationSummaryResponse(
        id=conversation.id,
        session_id=conversation.session_id,
        date=conversation.date.isoformat(),
        started_at=conversation.started_at.isoformat(),
        ended_at=conversation.ended_at.isoformat() if conversation.ended_at else None,
        message_count=conversation.message_count,
        latest_question=latest_question,
        latest_answer=latest_answer,
        answer_status_counts={status: status_counts.get(status, 0) for status in ANSWER_STATUSES},
        evidence_source_ids=sorted({item.source_id for item in evidence}),
        evidence_titles=sorted({item.title for item in evidence}),
    )


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(x_api_key: str | None = Header(default=None, alias="X-API-Key")):
    _validate_api_key(x_api_key)
    async with get_db() as db:
        result = await db.execute(
            select(Conversation)
            .where(Conversation.owner_id == configured_owner_id())
            .options(selectinload(Conversation.messages).selectinload(Message.evidence))
            .order_by(Conversation.started_at.desc())
        )
        conversations = list(result.scalars().all())
    return ConversationListResponse(
        total=len(conversations),
        conversations=[_summary_response(conversation) for conversation in conversations],
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: str,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
):
    _validate_api_key(x_api_key)
    async with get_db() as db:
        result = await db.execute(
            select(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.owner_id == configured_owner_id(),
            )
            .options(selectinload(Conversation.messages).selectinload(Message.evidence))
        )
        conversation = result.scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    summary = _summary_response(conversation)
    return ConversationDetailResponse(
        **summary.model_dump(),
        messages=[_message_response(message) for message in conversation.messages],
    )
