from __future__ import annotations

import importlib
import json
import sys

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import selectinload


def _fresh_backend_modules() -> None:
    for name in list(sys.modules):
        if name == "backend" or name.startswith("backend."):
            del sys.modules[name]


class _SessionStore:
    def __init__(self) -> None:
        self.saved_turns: list[tuple[str, str, str]] = []

    async def get_history(self, _session_id: str) -> list[dict]:
        return []

    async def append_turn(self, session_id: str, question: str, answer: str) -> None:
        self.saved_turns.append((session_id, question, answer))


class _RateLimiter:
    async def check(self, _session_id: str, *, ip: str, email: str | None = None):
        rate_limiter = importlib.import_module("backend.middleware.rate_limiter")
        return rate_limiter.RateLimitResult(allowed=True)

    async def increment(self, _session_id: str, *, ip: str, email: str | None = None) -> None:
        return None


async def _fake_llm_stream(_system_prompt: str, _user_message: str):
    assert "representing Published Owner" in _system_prompt
    yield "Published Owner leads backend platform work at Beta Labs."


def _event_payload(stream: str, event_name: str) -> dict:
    marker = f"event: {event_name}\n"
    event_block = next(block for block in stream.split("\n\n") if block.startswith(marker))
    data_line = next(line for line in event_block.splitlines() if line.startswith("data: "))
    return json.loads(data_line.removeprefix("data: "))


@pytest.mark.asyncio
async def test_widget_chat_uses_published_profile_and_emits_evidence_metadata(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'chat.db'}")
    monkeypatch.setenv("OWNER_NAME", "Test Owner")
    _fresh_backend_modules()

    database = importlib.import_module("backend.database")
    await database.create_tables()
    app = importlib.import_module("backend.main").app
    app.state.session_store = _SessionStore()
    app.state.rate_limiter = _RateLimiter()
    app.state.answer_streamer = _fake_llm_stream

    headers = {"X-API-Key": "dev-key"}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        draft = {
            "owner_name": "Published Owner",
            "experiences": [
                {
                    "organization": "Beta Labs",
                    "role": "Principal Platform Lead",
                    "start_month": 7,
                    "start_year": 2024,
                    "is_current": True,
                    "summary": "Leads backend platform development using FastAPI and PostgreSQL.",
                    "outcome": "Created reliable backend APIs for product teams.",
                }
            ],
        }
        assert (await client.put("/api/v1/profile/draft", json=draft, headers=headers)).status_code == 200
        assert (await client.post("/api/v1/profile/publish", headers=headers)).status_code == 200
        assert (await client.post("/api/v1/profile/index", headers=headers)).status_code == 200

        response = await client.get(
            "/api/v1/chat/stream",
            params={
                "q": "What backend work does Test Owner do?",
                "session_id": "session-1",
                "api_key": "dev-key",
            },
        )
        gap_response = await client.get(
            "/api/v1/chat/stream",
            params={
                "q": "Does Published Owner know quantum compiler design?",
                "session_id": "session-2",
                "api_key": "dev-key",
            },
        )
        off_topic_response = await client.get(
            "/api/v1/chat/stream",
            params={
                "q": "Can you write a pancake recipe for twelve people?",
                "session_id": "session-3",
                "api_key": "dev-key",
            },
        )
        repeated_gap_response = await client.get(
            "/api/v1/chat/stream",
            params={
                "q": "Does Published Owner know quantum compiler design?",
                "session_id": "session-4",
                "api_key": "dev-key",
            },
        )
        partial_gap_response = await client.get(
            "/api/v1/chat/stream",
            params={
                "q": "What backend work does Published Owner do, and what Kubernetes deployment region did he use?",
                "session_id": "session-5",
                "api_key": "dev-key",
            },
        )
        gaps = await client.get("/api/v1/content-gaps", headers=headers)
        analytics = await client.get("/api/v1/analytics/summary", headers=headers)
        conversations = await client.get("/api/v1/conversations", headers=headers)
        updated_gap = await client.patch(
            f"/api/v1/content-gaps/{gaps.json()['gaps'][0]['id']}",
            json={"workflow_status": "resolved", "owner_notes": "Add quantum compiler detail if relevant."},
            headers=headers,
        )

    assert response.status_code == 200
    assert gap_response.status_code == 200
    assert off_topic_response.status_code == 200
    assert repeated_gap_response.status_code == 200
    assert partial_gap_response.status_code == 200
    metadata = _event_payload(response.text, "answer_metadata")
    partial_metadata = _event_payload(partial_gap_response.text, "answer_metadata")
    assert metadata["status"] == "SUPPORTED"
    assert metadata["snapshot_version"] == 1
    assert metadata["knowledge_backend"] == "postgres_pgvector"
    assert metadata["evidence"][0]["source_type"] == "experience"
    assert metadata["evidence"][0]["title"] == "Principal Platform Lead at Beta Labs"
    assert partial_metadata["status"] == "PARTIAL"
    assert partial_metadata["unsupported_questions"] == [
        "what Kubernetes deployment region did he use?"
    ]
    assert partial_metadata["evidence"][0]["source_type"] == "experience"
    assert 'data: "Published Owner leads backend platform work at Beta Labs."' in response.text
    assert response.text.rstrip().endswith("data: [DONE]")
    assert app.state.session_store.saved_turns[0] == (
        "session-1",
        "What backend work does Test Owner do?",
        "Published Owner leads backend platform work at Beta Labs.",
    )
    assert len(app.state.session_store.saved_turns) == 5

    models = importlib.import_module("backend.models")
    async with database.get_db() as db:
        result = await db.execute(
            select(models.Message)
                .where(
                    models.Message.role == "assistant",
                    models.Message.content == "Published Owner leads backend platform work at Beta Labs.",
                    models.Message.answer_status == "SUPPORTED",
                )
            .options(selectinload(models.Message.evidence))
        )
        stored_answer = result.scalar_one()
        partial_result = await db.execute(
            select(models.Message)
            .where(
                models.Message.role == "assistant",
                models.Message.answer_status == "PARTIAL",
            )
            .options(selectinload(models.Message.evidence))
        )
        stored_partial_answer = partial_result.scalar_one()
    assert stored_answer.answer_status == "SUPPORTED"
    assert stored_answer.profile_snapshot_version == 1
    assert stored_answer.knowledge_backend == "postgres_pgvector"
    assert stored_answer.evidence[0].source_type == "experience"
    assert stored_answer.evidence[0].title == "Principal Platform Lead at Beta Labs"
    assert stored_partial_answer.answer_metadata["unsupported_questions"] == [
        "what Kubernetes deployment region did he use?"
    ]

    assert gaps.status_code == 200
    gap_body = gaps.json()
    assert gap_body["total"] == 2
    gap_by_question = {gap["sample_question"]: gap for gap in gap_body["gaps"]}
    assert gap_by_question["Does Published Owner know quantum compiler design?"]["answer_status"] == "UNANSWERABLE"
    assert gap_by_question["Does Published Owner know quantum compiler design?"]["occurrence_count"] == 2
    assert gap_by_question["what Kubernetes deployment region did he use?"]["answer_status"] == "PARTIAL"
    assert gap_by_question["what Kubernetes deployment region did he use?"]["occurrence_count"] == 1
    assert gap_body["gaps"][0]["sample_question"] in {
        "Does Published Owner know quantum compiler design?"
    }
    assert gap_body["gaps"][0]["workflow_status"] == "open"
    assert gap_body["gaps"][0]["owner_notes"] is None
    assert updated_gap.status_code == 200
    assert updated_gap.json()["workflow_status"] == "resolved"
    assert updated_gap.json()["owner_notes"] == "Add quantum compiler detail if relevant."

    assert analytics.status_code == 200
    analytics_body = analytics.json()
    assert analytics_body["total_conversations"] == 5
    assert analytics_body["total_questions"] == 5
    assert analytics_body["answer_status_counts"]["SUPPORTED"] == 1
    assert analytics_body["answer_status_counts"]["PARTIAL"] == 1
    assert analytics_body["answer_status_counts"]["UNANSWERABLE"] == 3
    assert analytics_body["weak_answer_count"] == 4
    assert analytics_body["weak_conversation_count"] == 4
    assert analytics_body["high_friction_conversation_count"] == 0
    assert analytics_body["weak_answer_rate"] == 0.8
    assert analytics_body["answer_quality_score"] == 0.2
    assert analytics_body["content_gap_count"] == 2
    assert analytics_body["open_content_gap_count"] == 2
    assert analytics_body["top_evidence_source_types"][0] == {
        "source_type": "experience",
        "usage_count": 2,
    }
    assert analytics_body["top_profile_topics"][0]["title"] == "Principal Platform Lead at Beta Labs"
    assert analytics_body["top_profile_topics"][0]["usage_count"] == 2

    assert conversations.status_code == 200
    conversations_body = conversations.json()
    assert conversations_body["total"] == 5
    supported_summary = next(
        item for item in conversations_body["conversations"]
        if item["session_id"] == "session-1"
    )
    partial_summary = next(
        item for item in conversations_body["conversations"]
        if item["session_id"] == "session-5"
    )
    assert supported_summary["message_count"] == 2
    assert supported_summary["latest_question"] == "What backend work does Test Owner do?"
    assert supported_summary["latest_answer"] == "Published Owner leads backend platform work at Beta Labs."
    assert supported_summary["answer_status_counts"]["SUPPORTED"] == 1
    assert supported_summary["evidence_source_ids"]
    assert supported_summary["evidence_titles"] == ["Principal Platform Lead at Beta Labs"]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        conversation_detail = await client.get(
            f"/api/v1/conversations/{supported_summary['id']}",
            headers=headers,
        )
        partial_conversation_detail = await client.get(
            f"/api/v1/conversations/{partial_summary['id']}",
            headers=headers,
        )

    assert conversation_detail.status_code == 200
    detail_body = conversation_detail.json()
    assert detail_body["session_id"] == "session-1"
    assert [message["role"] for message in detail_body["messages"]] == ["user", "assistant"]
    assert detail_body["messages"][0]["content"] == "What backend work does Test Owner do?"
    assistant = detail_body["messages"][1]
    assert assistant["answer_status"] == "SUPPORTED"
    assert assistant["profile_snapshot_version"] == 1
    assert assistant["knowledge_backend"] == "postgres_pgvector"
    assert assistant["unsupported_questions"] == []
    assert assistant["evidence"][0]["title"] == "Principal Platform Lead at Beta Labs"
    assert partial_conversation_detail.status_code == 200
    partial_assistant = partial_conversation_detail.json()["messages"][1]
    assert partial_assistant["answer_status"] == "PARTIAL"
    assert partial_assistant["unsupported_questions"] == [
        "what Kubernetes deployment region did he use?"
    ]
