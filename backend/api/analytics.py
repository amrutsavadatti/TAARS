"""Owner-facing dashboard analytics endpoints."""

from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from backend.database import get_db
from backend.models import ContentGap, Conversation, Message, MessageEvidence
from backend.owner import configured_owner_id

router = APIRouter(tags=["analytics"])
ANSWER_STATUSES = ("SUPPORTED", "PARTIAL", "UNANSWERABLE")


class EvidenceSourceTypeMetric(BaseModel):
    source_type: str
    usage_count: int


class ProfileTopicMetric(BaseModel):
    source_type: str
    source_id: str
    title: str
    usage_count: int


class AnalyticsSummaryResponse(BaseModel):
    total_conversations: int
    total_questions: int
    answer_status_counts: dict[str, int]
    weak_answer_count: int
    weak_conversation_count: int
    high_friction_conversation_count: int
    weak_answer_rate: float
    answer_quality_score: float
    content_gap_count: int
    open_content_gap_count: int
    top_evidence_source_types: list[EvidenceSourceTypeMetric]
    top_profile_topics: list[ProfileTopicMetric]


def _validate_api_key(api_key: str | None) -> None:
    if not api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header.")


@router.get("/analytics/summary", response_model=AnalyticsSummaryResponse)
async def read_analytics_summary(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
):
    _validate_api_key(x_api_key)
    owner_id = configured_owner_id()
    async with get_db() as db:
        conversations = list((await db.execute(
            select(Conversation.id).where(Conversation.owner_id == owner_id)
        )).scalars().all())
        if not conversations:
            return AnalyticsSummaryResponse(
                total_conversations=0,
                total_questions=0,
                answer_status_counts={status: 0 for status in ANSWER_STATUSES},
                weak_answer_count=0,
                weak_conversation_count=0,
                high_friction_conversation_count=0,
                weak_answer_rate=0.0,
                answer_quality_score=1.0,
                content_gap_count=0,
                open_content_gap_count=0,
                top_evidence_source_types=[],
                top_profile_topics=[],
            )
        assistant_messages = list((await db.execute(
            select(Message).where(
                Message.role == "assistant",
                Message.conversation_id.in_(conversations),
            )
        )).scalars().all())
        evidence_rows = list((await db.execute(
            select(MessageEvidence)
            .join(Message, MessageEvidence.message_id == Message.id)
            .where(
                Message.role == "assistant",
                Message.conversation_id.in_(conversations),
            )
        )).scalars().all())
        content_gap_count = len(list((await db.execute(
            select(ContentGap.id).where(ContentGap.owner_id == owner_id)
        )).scalars().all()))
        open_content_gap_count = len(list((await db.execute(
            select(ContentGap.id).where(
                ContentGap.owner_id == owner_id,
                ContentGap.workflow_status == "open",
            )
        )).scalars().all()))

    status_counts = Counter(
        message.answer_status
        for message in assistant_messages
        if message.answer_status in ANSWER_STATUSES
    )
    normalized_status_counts = {
        status: status_counts.get(status, 0)
        for status in ANSWER_STATUSES
    }
    total_questions = len(assistant_messages)
    weak_answer_count = (
        normalized_status_counts["PARTIAL"]
        + normalized_status_counts["UNANSWERABLE"]
    )
    weak_answer_rate = round(weak_answer_count / total_questions, 4) if total_questions else 0.0
    answer_quality_score = round(1.0 - weak_answer_rate, 4)
    weak_counts_by_conversation = Counter(
        message.conversation_id
        for message in assistant_messages
        if message.answer_status in {"PARTIAL", "UNANSWERABLE"}
    )
    weak_conversation_count = len(weak_counts_by_conversation)
    high_friction_conversation_count = sum(
        1 for count in weak_counts_by_conversation.values() if count > 1
    )

    source_type_counts = Counter(row.source_type for row in evidence_rows)
    topic_counts = Counter(
        (row.source_type, row.source_id, row.title)
        for row in evidence_rows
    )
    return AnalyticsSummaryResponse(
        total_conversations=len(conversations),
        total_questions=total_questions,
        answer_status_counts=normalized_status_counts,
        weak_answer_count=weak_answer_count,
        weak_conversation_count=weak_conversation_count,
        high_friction_conversation_count=high_friction_conversation_count,
        weak_answer_rate=weak_answer_rate,
        answer_quality_score=answer_quality_score,
        content_gap_count=content_gap_count,
        open_content_gap_count=open_content_gap_count,
        top_evidence_source_types=[
            EvidenceSourceTypeMetric(source_type=source_type, usage_count=count)
            for source_type, count in source_type_counts.most_common(10)
        ],
        top_profile_topics=[
            ProfileTopicMetric(
                source_type=source_type,
                source_id=source_id,
                title=title,
                usage_count=count,
            )
            for (source_type, source_id, title), count in topic_counts.most_common(10)
        ],
    )
