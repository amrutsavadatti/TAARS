from __future__ import annotations

from collections.abc import AsyncIterator

import pytest

from backend.answer_engine import AnswerEngine
from backend.knowledge_backend import EvidenceCandidate, RetrievalResult
from backend.question_planner import deterministic_question_plan, PlannedSubquestion, QuestionPlan, split_subquestions


class FakeKnowledgeBackend:
    name = "fake_pgvector"
    version = "fake-v1"

    def __init__(self, candidates: list[EvidenceCandidate]) -> None:
        self.candidates = candidates
        self.queries: list[str] = []

    async def retrieve(self, db, owner_id: str, question: str, *, limit: int = 3) -> RetrievalResult:
        self.queries.append(question)
        return RetrievalResult(
            owner_name="Test Owner",
            snapshot_version=7,
            candidates=self.candidates[:limit],
        )


class QueryMappedKnowledgeBackend:
    name = "fake_pgvector"
    version = "fake-v1"

    def __init__(self, candidates_by_query: dict[str, list[EvidenceCandidate]]) -> None:
        self.candidates_by_query = candidates_by_query
        self.queries: list[str] = []

    async def retrieve(self, db, owner_id: str, question: str, *, limit: int = 3) -> RetrievalResult:
        self.queries.append(question)
        return RetrievalResult(
            owner_name="Test Owner",
            snapshot_version=7,
            candidates=self.candidates_by_query.get(question, [])[:limit],
        )


class FakeQuestionPlanner:
    def __init__(self, plan: QuestionPlan) -> None:
        self.fixed_plan = plan

    async def plan(self, question: str) -> QuestionPlan:
        return self.fixed_plan


async def fake_streamer(system_prompt: str, user_message: str) -> AsyncIterator[str]:
    assert "owner-approved evidence" in system_prompt
    assert "exp_1" in system_prompt
    assert user_message == "What backend experience does Test Owner have?"
    yield "Test Owner has backend platform experience using FastAPI and PostgreSQL."


def test_question_planner_splits_and_followup_subquestions():
    assert split_subquestions(
        "What backend work has Amrut done, and what Kubernetes deployment region did he use?"
    ) == [
        "What backend work has Amrut done",
        "what Kubernetes deployment region did he use?",
    ]


def test_question_planner_allows_profile_location_questions():
    plan = deterministic_question_plan("Where is Amrut based today?")

    assert plan.subquestions[0].allowed is True
    assert plan.subquestions[0].domain == "profile"


@pytest.mark.asyncio
async def test_answer_engine_uses_llm_streamer_for_supported_evidence():
    engine = AnswerEngine(
        knowledge_backend=FakeKnowledgeBackend(
            [
                EvidenceCandidate(
                    chunk_id="chunk_1",
                    source_type="experience",
                    source_id="exp_1",
                    title="Platform Lead at Beta Labs",
                    quote="Leads backend platform development using FastAPI and PostgreSQL.",
                    text="experience Platform Lead backend FastAPI PostgreSQL",
                    metadata={},
                    relevance=0.9,
                )
            ]
        ),
        token_streamer=fake_streamer,
    )

    response = await engine.answer(
        await engine.plan(None, "test_owner", "What backend experience does Test Owner have?")
    )

    assert response.status == "SUPPORTED"
    assert response.answer == "Test Owner has backend platform experience using FastAPI and PostgreSQL."
    assert response.snapshot_version == 7
    assert response.evidence[0].source_id == "exp_1"


@pytest.mark.asyncio
async def test_answer_engine_records_retrieval_experiment_metadata(monkeypatch):
    monkeypatch.setattr("backend.answer_engine.settings.retrieval_backend", "ab")
    monkeypatch.setattr("backend.answer_engine.settings.retrieval_ab_salt", "stable-test-salt")
    engine = AnswerEngine(
        knowledge_backend=FakeKnowledgeBackend(
            [
                EvidenceCandidate(
                    chunk_id="chunk_1",
                    source_type="experience",
                    source_id="exp_1",
                    title="Platform Lead at Beta Labs",
                    quote="Leads backend platform development using FastAPI and PostgreSQL.",
                    text="experience Platform Lead backend FastAPI PostgreSQL",
                    metadata={},
                    relevance=0.9,
                )
            ]
        ),
        token_streamer=fake_streamer,
    )

    response = await engine.answer(
        await engine.plan(None, "test_owner", "What backend experience does Test Owner have?")
    )

    assert response.retrieval_experiment == {
        "mode": "ab",
        "assignment_salt": "stable-test-salt",
        "backend": "fake_pgvector",
        "backend_version": "fake-v1",
    }


@pytest.mark.asyncio
async def test_answer_engine_refuses_without_sufficient_evidence():
    async def failing_streamer(system_prompt: str, user_message: str) -> AsyncIterator[str]:
        raise AssertionError("LLM should not be called for unanswerable questions")
        yield ""

    engine = AnswerEngine(
        knowledge_backend=FakeKnowledgeBackend([]),
        token_streamer=failing_streamer,
    )

    response = await engine.answer(await engine.plan(None, "test_owner", "Can you make pancakes?"))

    assert response.status == "UNANSWERABLE"
    assert response.evidence == []
    assert "don't have enough information" in response.answer.lower()


@pytest.mark.asyncio
async def test_answer_engine_rejects_disallowed_question_before_retrieval():
    backend = FakeKnowledgeBackend(
        [
            EvidenceCandidate(
                chunk_id="chunk_mars",
                source_type="project",
                source_id="proj_mars",
                title="MARS",
                quote="Built React widgets for an AI product support IDE.",
                text="project MARS React widgets",
                metadata={},
                relevance=0.9,
            )
        ]
    )
    engine = AnswerEngine(knowledge_backend=backend)

    response = await engine.answer(
        await engine.plan(None, "test_owner", "What is weather at Amrut's current location?")
    )

    assert backend.queries == []
    assert response.status == "UNANSWERABLE"
    assert response.evidence == []
    assert "weather" in response.answer.lower()
    assert "MARS" not in response.answer


@pytest.mark.asyncio
async def test_answer_engine_retrieves_only_allowed_subquestions_and_coalesces_limitations():
    async def failing_streamer(system_prompt: str, user_message: str) -> AsyncIterator[str]:
        raise ValueError("No model in local tests.")
        yield ""

    backend = FakeKnowledgeBackend(
        [
            EvidenceCandidate(
                chunk_id="chunk_projects",
                source_type="project",
                source_id="proj_projects",
                title="Career assistant",
                quote="Built a canonical profile workflow and retrieval contract.",
                text="project Career assistant retrieval profile",
                metadata={},
                relevance=0.9,
            )
        ]
    )
    planner = FakeQuestionPlanner(
        QuestionPlan(
            [
                PlannedSubquestion(
                    text="What projects has Amrut built?",
                    allowed=True,
                    domain="profile",
                    reason="Profile project question.",
                ),
                PlannedSubquestion(
                    text="what is the weather at Amrut's current location?",
                    allowed=False,
                    domain="external_or_live",
                    reason="Requires live weather.",
                ),
            ]
        )
    )
    engine = AnswerEngine(
        knowledge_backend=backend,
        token_streamer=failing_streamer,
        question_planner=planner,
    )

    response = await engine.answer(
        await engine.plan(
            None,
            "test_owner",
            "What projects has Amrut built, and what is the weather at Amrut's current location?",
        )
    )

    assert backend.queries == ["What projects has Amrut built?"]
    assert response.status == "PARTIAL"
    assert response.evidence[0].source_id == "proj_projects"
    assert "Career assistant" in response.answer
    assert "weather" in response.answer.lower()
    assert response.unsupported_questions == [
        "what is the weather at Amrut's current location?"
    ]


@pytest.mark.asyncio
async def test_answer_engine_marks_mixed_supported_and_missing_profile_subquestions_partial():
    async def partial_streamer(system_prompt: str, user_message: str) -> AsyncIterator[str]:
        assert "published profile cannot answer: What Kubernetes deployment region did Amrut use?" in system_prompt
        yield "Test Owner has backend evidence, but the deployment region is not in the profile."

    backend = QueryMappedKnowledgeBackend(
        {
            "What backend work has Amrut done?": [
                EvidenceCandidate(
                    chunk_id="chunk_backend",
                    source_type="experience",
                    source_id="exp_backend",
                    title="Platform Lead at Beta Labs",
                    quote="Led backend API work using FastAPI and PostgreSQL.",
                    text="experience Platform Lead backend APIs FastAPI PostgreSQL",
                    metadata={},
                    relevance=0.9,
                )
            ],
            "What Kubernetes deployment region did Amrut use?": [],
        }
    )
    planner = FakeQuestionPlanner(
        QuestionPlan(
            [
                PlannedSubquestion(
                    text="What backend work has Amrut done?",
                    allowed=True,
                    domain="profile",
                    reason="Profile work question.",
                ),
                PlannedSubquestion(
                    text="What Kubernetes deployment region did Amrut use?",
                    allowed=True,
                    domain="profile",
                    reason="Profile implementation-detail question.",
                ),
            ]
        )
    )
    engine = AnswerEngine(
        knowledge_backend=backend,
        token_streamer=partial_streamer,
        question_planner=planner,
    )

    response = await engine.answer(
        await engine.plan(
            None,
            "test_owner",
            "What backend work has Amrut done, and what Kubernetes deployment region did Amrut use?",
        )
    )

    assert backend.queries == [
        "What backend work has Amrut done?",
        "What Kubernetes deployment region did Amrut use?",
    ]
    assert response.status == "PARTIAL"
    assert response.evidence[0].source_id == "exp_backend"
    assert response.unsupported_questions == [
        "What Kubernetes deployment region did Amrut use?"
    ]
    assert "deployment region is not in the profile" in response.answer


@pytest.mark.asyncio
async def test_answer_engine_does_not_answer_unsupported_explanation_subquestion():
    async def poisoned_streamer(system_prompt: str, user_message: str) -> AsyncIterator[str]:
        yield "Test Owner used Java. Inversion of Control in Spring Boot means generic framework knowledge."

    engine = AnswerEngine(
        knowledge_backend=FakeKnowledgeBackend(
            [
                EvidenceCandidate(
                    chunk_id="chunk_java",
                    source_type="project",
                    source_id="proj_java",
                    title="RAFT Consensus Visualization Tool",
                    quote="Built a realtime distributed cluster visualization tool using Java Spring Boot.",
                    text="project RAFT Consensus Visualization Tool Java Spring Boot",
                    metadata={},
                    relevance=0.9,
                )
            ]
        ),
        token_streamer=poisoned_streamer,
    )

    response = await engine.answer(
        await engine.plan(
            None,
            "test_owner",
            "What project did he use Java for and explain IoC of Spring Boot?",
        )
    )

    assert response.status == "PARTIAL"
    assert "RAFT Consensus Visualization Tool" in response.answer
    assert "Inversion of Control" not in response.answer
    assert "generic framework knowledge" not in response.answer
    assert "does not contain enough detail" in response.answer


@pytest.mark.asyncio
async def test_answer_engine_uses_llm_for_partial_non_explanatory_answers():
    async def partial_streamer(system_prompt: str, user_message: str) -> AsyncIterator[str]:
        assert "partially supports" in system_prompt
        yield "Test Owner has some backend evidence, but the profile is missing details."

    engine = AnswerEngine(
        knowledge_backend=FakeKnowledgeBackend(
            [
                EvidenceCandidate(
                    chunk_id="chunk_partial",
                    source_type="skill",
                    source_id="skill_backend",
                    title="Backend systems",
                    quote="Builds durable APIs.",
                    text="skill Backend systems APIs",
                    metadata={},
                    relevance=0.12,
                )
            ]
        ),
        token_streamer=partial_streamer,
    )

    response = await engine.answer(await engine.plan(None, "test_owner", "Tell me about backend APIs"))

    assert response.status == "PARTIAL"
    assert response.answer == "Test Owner has some backend evidence, but the profile is missing details."
