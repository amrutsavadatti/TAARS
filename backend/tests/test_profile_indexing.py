from __future__ import annotations

import importlib
import sys

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend.knowledge_backend import build_profile_chunks


def _fresh_backend_modules() -> None:
    for name in list(sys.modules):
        if name == "backend" or name.startswith("backend."):
            del sys.modules[name]


async def _save_and_publish_profile(client: AsyncClient, headers: dict[str, str], *, project_outcome: str):
    draft = {
        "owner_name": "Test Owner",
        "experiences": [
            {
                "id": "exp_current",
                "organization": "Beta Labs",
                "role": "Principal Platform Lead",
                "start_month": 7,
                "start_year": 2024,
                "is_current": True,
                "summary": "Leads backend platform development using FastAPI and PostgreSQL.",
                "outcome": "Created reliable backend APIs for product teams.",
                "display_order": 0,
                "answer_priority": 0,
                "featured": True,
            },
            {
                "id": "exp_archive",
                "organization": "Archive Corp",
                "role": "Backend Engineer",
                "start_month": 1,
                "start_year": 2020,
                "end_month": 6,
                "end_year": 2022,
                "summary": "Built backend services for internal reporting with PostgreSQL.",
                "outcome": "Supported reporting workflows before the current platform role.",
                "display_order": 2,
                "answer_priority": 4,
            },
            {
                "id": "exp_private",
                "organization": "Private Co",
                "role": "Confidential Advisor",
                "start_month": 1,
                "start_year": 2023,
                "end_month": 12,
                "end_year": 2023,
                "summary": "Private confidential advisory work.",
                "outcome": "This private experience should not be indexed.",
                "visibility": "private",
                "display_order": 3,
            }
        ],
        "projects": [
            {
                "id": "proj_career_assistant",
                "name": "Career assistant",
                "summary": "Built a canonical profile workflow and retrieval contract for evidenced career answers.",
                "problem": "Visitors needed evidence-backed answers about backend systems work.",
                "contribution": "Built a canonical profile workflow and retrieval contract.",
                "outcome": project_outcome,
                "technologies": ["FastAPI", "PostgreSQL", "pgvector"],
                "start_month": 2,
                "start_year": 2024,
                "end_month": 6,
                "end_year": 2024,
                "display_order": 0,
                "answer_priority": 0,
                "featured": True,
                "is_current": True,
            },
            {
                "id": "proj_legacy_reporting",
                "name": "Legacy reporting",
                "summary": "Built older reporting tools for Archive Corp backend workflows.",
                "problem": "Archive Corp needed internal reporting tools.",
                "contribution": "Built PostgreSQL-backed reporting services.",
                "outcome": "Made older reporting work still relevant to backend profile questions.",
                "technologies": ["PostgreSQL"],
                "start_month": 3,
                "start_year": 2021,
                "end_month": 12,
                "end_year": 2021,
                "display_order": 2,
                "answer_priority": 5,
            },
            {
                "id": "proj_private_launch",
                "name": "Private launch plan",
                "summary": "Prepared confidential launch sequencing and rollout documentation.",
                "problem": "Internal launch sequencing needed documentation.",
                "contribution": "Prepared confidential rollout notes.",
                "outcome": "Kept private launch details out of public answers.",
                "technologies": ["InternalOnlyTool"],
                "start_month": 1,
                "start_year": 2025,
                "end_month": 2,
                "end_year": 2025,
                "visibility": "private",
                "display_order": 1,
            },
        ],
        "skills": [
            {
                "id": "skill_backend",
                "name": "Backend systems",
                "category": "Engineering",
                "aliases": ["APIs", "PostgreSQL"],
                "context": "Builds durable APIs and data-backed product systems.",
                "evidence": "Published profile API and pgvector indexing flow.",
                "display_order": 0,
            },
            {
                "id": "skill_private",
                "name": "Confidential systems",
                "category": "Private",
                "context": "Private skill context must not be indexed.",
                "evidence": "Private evidence.",
                "visibility": "private",
                "display_order": 1,
            }
        ],
        "education": [
            {
                "id": "edu_state",
                "institution": "State University",
                "credential": "BS",
                "field": "Computer Science",
                "start_month": 8,
                "start_year": 2016,
                "end_month": 5,
                "end_year": 2020,
                "summary": "Studied computer science foundations before backend engineering roles.",
                "outcome": "Built a foundation in distributed systems and databases.",
                "display_order": 0,
                "answer_priority": 2,
            },
            {
                "id": "edu_private",
                "institution": "Private Academy",
                "credential": "Private credential",
                "start_month": 1,
                "start_year": 2015,
                "end_month": 1,
                "end_year": 2016,
                "summary": "Private education detail.",
                "outcome": "Should not be indexed.",
                "visibility": "private",
                "display_order": 1,
            }
        ],
        "achievements": [
            {
                "id": "ach_platform_quality",
                "title": "Platform quality recognition",
                "summary": "Recognized for improving API reliability and evidence-backed product workflows.",
                "outcome": "Made platform work easier for product teams to trust.",
                "month": 6,
                "year": 2024,
                "display_order": 0,
                "answer_priority": 1,
                "featured": True,
            },
            {
                "id": "ach_private",
                "title": "Private achievement",
                "summary": "Private achievement detail.",
                "outcome": "Should not be indexed.",
                "visibility": "private",
                "display_order": 1,
            }
        ],
        "certifications": [
            {
                "id": "cert_private",
                "name": "Private Certification",
                "issuer": "Private Issuer",
                "issue_month": 1,
                "issue_year": 2022,
                "summary": "Private certification detail.",
                "evidence": "Should not be indexed.",
                "visibility": "private",
                "display_order": 0,
            }
        ],
        "personal_topics": [
            {
                "id": "topic_keyboards",
                "category": "Interests",
                "detail": "Enjoys building mechanical keyboards.",
                "approved": True,
                "featured": True,
                "display_order": 0,
                "answer_priority": 5,
            },
            {
                "category": "Private",
                "detail": "This personal detail must never be indexed.",
                "approved": False,
                "display_order": 1,
            },
        ],
    }
    save = await client.put("/api/v1/profile/draft", json=draft, headers=headers)
    assert save.status_code == 200
    published = await client.post("/api/v1/profile/publish", headers=headers)
    assert published.status_code == 200
    return save.json(), published.json()


def test_long_profile_records_are_split_into_passage_chunks():
    chunks = build_profile_chunks({
        "experiences": [
            {
                "id": "exp_long",
                "organization": "Beta Labs",
                "role": "Platform Lead",
                "summary": (
                    "Built profile APIs for owner-reviewed career facts. "
                    "Created retrieval diagnostics for evidence scoring. "
                    "Improved content gap analytics for partial answers. "
                    "Documented quality metrics for dashboard review."
                ),
                "outcome": "Made profile quality easier to inspect.",
                "display_order": 0,
            }
        ]
    })

    assert len(chunks) >= 2
    assert {chunk.source_id for chunk in chunks} == {"exp_long"}
    assert {chunk.metadata["passage_index"] for chunk in chunks} == set(range(len(chunks)))
    assert all(chunk.metadata["source_record_id"] == "exp_long" for chunk in chunks)

    unpunctuated_chunks = build_profile_chunks({
        "projects": [
            {
                "id": "proj_long",
                "name": "Long project",
                "summary": " ".join(f"token{index}" for index in range(90)),
                "problem": "Long text needed passage splitting",
                "contribution": "Created a long unpunctuated test record",
                "outcome": "Made token-window fallback visible",
                "display_order": 0,
            }
        ]
    })
    assert len(unpunctuated_chunks) >= 2
    assert {chunk.metadata["source_record_id"] for chunk in unpunctuated_chunks} == {"proj_long"}


@pytest.mark.asyncio
async def test_published_profile_can_be_indexed_and_queried_with_evidence(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'profiles.db'}")
    monkeypatch.setenv("OWNER_NAME", "Test Owner")
    monkeypatch.setenv("LLM_API_KEY", "")
    _fresh_backend_modules()

    database = importlib.import_module("backend.database")
    await database.create_tables()
    app = importlib.import_module("backend.main").app

    headers = {"X-API-Key": "dev-key"}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        saved, published_v1 = await _save_and_publish_profile(
            client,
            headers,
            project_outcome="Created a stable profile snapshot for future pgvector indexing.",
        )
        project_id = saved["projects"][0]["id"]

        status_before = await client.get("/api/v1/profile/index-status", headers=headers)
        assert status_before.status_code == 200
        assert status_before.json()["published_version"] is None
        assert status_before.json()["candidate_version"] == 1
        assert status_before.json()["indexed_version"] is None

        indexed = await client.post("/api/v1/profile/index", headers=headers)
        assert indexed.status_code == 200
        indexed_body = indexed.json()
        assert indexed_body["published_version"] == 1
        assert indexed_body["candidate_version"] is None
        assert indexed_body["indexed_version"] == 1
        assert indexed_body["indexed_backend_version"] == "profile-hash-384-v5"
        assert indexed_body["requested_embedding_provider"] == "openai"
        assert indexed_body["actual_embedding_provider"] == "hash"
        assert indexed_body["embedding_fallback_used"] is True
        assert indexed_body["last_embedding_error"] is None
        assert indexed_body["chunk_count"] >= 3
        assert indexed_body["chunk_count"] > (
            len(saved["experiences"]) + len(saved["projects"]) + len(saved["skills"])
        )
        assert {chunk["source_id"] for chunk in indexed_body["chunks"]} >= {
            published_v1["snapshot"]["experiences"][0]["id"],
            project_id,
        }
        assert "Private launch plan" not in {chunk["title"] for chunk in indexed_body["chunks"]}
        assert "Confidential Advisor at Private Co" not in {chunk["title"] for chunk in indexed_body["chunks"]}
        assert "Confidential systems" not in {chunk["title"] for chunk in indexed_body["chunks"]}
        assert "Private credential at Private Academy" not in {chunk["title"] for chunk in indexed_body["chunks"]}
        assert "Private Certification from Private Issuer" not in {chunk["title"] for chunk in indexed_body["chunks"]}
        assert "Private achievement" not in {chunk["title"] for chunk in indexed_body["chunks"]}
        assert "Interests" in {chunk["title"] for chunk in indexed_body["chunks"]}
        topic_chunk = next(chunk for chunk in indexed_body["chunks"] if chunk["title"] == "Interests")

        answer = await client.post(
            "/api/v1/ask",
            json={"question": "What backend experience does Test Owner have?"},
            headers=headers,
        )
        assert answer.status_code == 200
        answer_body = answer.json()
        assert answer_body["snapshot_version"] == 1
        assert answer_body["status"] == "SUPPORTED"
        assert answer_body["knowledge_backend"] == "postgres_pgvector"
        assert "backend" in answer_body["answer"].lower()
        assert answer_body["evidence"]
        assert answer_body["evidence"][0]["source_id"] in {
            published_v1["snapshot"]["experiences"][0]["id"],
            project_id,
            saved["skills"][0]["id"],
        }
        assert answer_body["evidence"][0]["quote"]

        debug = await client.post(
            "/api/v1/profile/retrieval-debug",
            json={"question": "What backend experience does Test Owner have?"},
            headers=headers,
        )
        assert debug.status_code == 200
        debug_body = debug.json()
        assert debug_body["answer_status"] == "SUPPORTED"
        assert debug_body["snapshot_version"] == 1
        assert debug_body["knowledge_backend"] == "postgres_pgvector"
        assert "backend" in debug_body["query_terms"]
        assert debug_body["expanded_terms"]
        assert debug_body["candidates"]
        assert debug_body["selected_evidence"]
        top_candidate = debug_body["candidates"][0]
        assert top_candidate["rank"] == 1
        assert top_candidate["selected"] is True
        assert top_candidate["source_id"] in {
            published_v1["snapshot"]["experiences"][0]["id"],
            project_id,
            saved["skills"][0]["id"],
        }
        assert 0 <= top_candidate["lexical_overlap"] <= 1
        assert 0 <= top_candidate["final_relevance"] <= 1

        current_role_debug = await client.post(
            "/api/v1/profile/retrieval-debug",
            json={"question": "What is Test Owner's current role?"},
            headers=headers,
        )
        assert current_role_debug.status_code == 200
        current_role_body = current_role_debug.json()
        assert current_role_body["candidates"][0]["source_id"] == published_v1["snapshot"]["experiences"][0]["id"]
        assert current_role_body["candidates"][0]["metadata"]["is_current"] is True

        skill_debug = await client.post(
            "/api/v1/profile/retrieval-debug",
            json={"question": "What PostgreSQL skills does Test Owner have?"},
            headers=headers,
        )
        assert skill_debug.status_code == 200
        skill_body = skill_debug.json()
        assert skill_body["candidates"][0]["source_type"] == "skill"

        topic_debug = await client.post(
            "/api/v1/profile/retrieval-debug",
            json={"question": "What interests should I know about?"},
            headers=headers,
        )
        assert topic_debug.status_code == 200
        topic_candidate = next(
            candidate for candidate in topic_debug.json()["candidates"]
            if candidate["chunk_id"] == topic_chunk["id"]
        )
        assert topic_candidate["metadata"]["featured"] is True

        chronology_debug = await client.post(
            "/api/v1/profile/retrieval-debug",
            json={"question": "Walk me through Test Owner's career."},
            headers=headers,
        )
        assert chronology_debug.status_code == 200
        chronology_ids = [candidate["source_id"] for candidate in chronology_debug.json()["candidates"][:3]]
        assert chronology_ids == ["edu_state", "exp_archive", "exp_current"]

        before_current_debug = await client.post(
            "/api/v1/profile/retrieval-debug",
            json={"question": "What did Test Owner do before his current role?"},
            headers=headers,
        )
        assert before_current_debug.status_code == 200
        assert before_current_debug.json()["candidates"][0]["source_id"] == "exp_archive"

        broad_debug = await client.post(
            "/api/v1/profile/retrieval-debug",
            json={"question": "What should I know about Test Owner?"},
            headers=headers,
        )
        assert broad_debug.status_code == 200
        broad_ids = [candidate["source_id"] for candidate in broad_debug.json()["candidates"][:3]]
        assert broad_ids == ["exp_current", "proj_career_assistant", "ach_platform_quality"]

        archive_debug = await client.post(
            "/api/v1/profile/retrieval-debug",
            json={"question": "What backend work did Test Owner do at Archive Corp?"},
            headers=headers,
        )
        assert archive_debug.status_code == 200
        assert archive_debug.json()["candidates"][0]["source_id"] == "exp_archive"

        current_projects_debug = await client.post(
            "/api/v1/profile/retrieval-debug",
            json={"question": "What current projects should I know about?"},
            headers=headers,
        )
        assert current_projects_debug.status_code == 200
        assert current_projects_debug.json()["candidates"][0]["source_id"] == "proj_career_assistant"

        important_projects_debug = await client.post(
            "/api/v1/profile/retrieval-debug",
            json={"question": "Tell me about Test Owner's most important projects."},
            headers=headers,
        )
        assert important_projects_debug.status_code == 200
        assert important_projects_debug.json()["candidates"][0]["source_id"] == "proj_career_assistant"

        weather_debug = await client.post(
            "/api/v1/profile/retrieval-debug",
            json={"question": "What is weather at Amrut's current location?"},
            headers=headers,
        )
        assert weather_debug.status_code == 200
        weather_debug_body = weather_debug.json()
        assert weather_debug_body["answer_status"] == "UNANSWERABLE"
        assert weather_debug_body["planned_subquestions"] == [
            {
                "text": "What is weather at Amrut's current location?",
                "allowed": False,
                "domain": "external_or_live",
                "reason": "Requires live, external, or non-profile information.",
            }
        ]
        assert weather_debug_body["selected_evidence"] == []
        assert weather_debug_body["candidates"] == []

        models = importlib.import_module("backend.models")
        async with database.get_db() as db:
            log_result = await db.execute(
                select(models.QuestionPlanLog)
                .where(models.QuestionPlanLog.question == "What is weather at Amrut's current location?")
            )
            question_plan_log = log_result.scalar_one()
        assert question_plan_log.planned_subquestions[0]["allowed"] is False

        eval_response = await client.post("/api/v1/profile/retrieval-eval", headers=headers)
        assert eval_response.status_code == 200
        eval_body = eval_response.json()
        assert eval_body["total"] == 17
        assert eval_body["passed"] + eval_body["failed"] == eval_body["total"]
        assert eval_body["pass_rate"] == round(eval_body["passed"] / eval_body["total"], 4)
        assert eval_body["failed_case_ids"] == [
            case["id"] for case in eval_body["cases"] if not case["passed"]
        ]
        eval_cases = {case["id"]: case for case in eval_body["cases"]}
        assert eval_cases["current_role"]["expected_source_ids"] == ["exp_current"]
        assert eval_cases["current_role"]["selected_source_ids"][0] == "exp_current"
        assert eval_cases["current_role"]["passed"] is True
        assert eval_cases["postgresql_skill"]["expected_source_ids"] == ["skill_backend"]
        assert eval_cases["postgresql_skill"]["selected_source_ids"][0] == "skill_backend"
        assert eval_cases["postgresql_skill"]["passed"] is True
        assert eval_cases["career_chronology"]["selected_source_ids"][:3] == [
            "edu_state",
            "exp_archive",
            "exp_current",
        ]
        assert eval_cases["career_chronology"]["passed"] is True
        assert eval_cases["before_current_role"]["selected_source_ids"][0] == "exp_archive"
        assert eval_cases["before_current_role"]["passed"] is True
        assert eval_cases["broad_summary"]["selected_source_ids"][:3] == [
            "exp_current",
            "proj_career_assistant",
            "ach_platform_quality",
        ]
        assert eval_cases["broad_summary"]["passed"] is True
        assert eval_cases["archive_backend_work"]["selected_source_ids"][0] == "exp_archive"
        assert eval_cases["archive_backend_work"]["passed"] is True
        assert eval_cases["current_projects"]["selected_source_ids"][0] == "proj_career_assistant"
        assert eval_cases["current_projects"]["passed"] is True
        assert eval_cases["important_projects"]["selected_source_ids"][0] == "proj_career_assistant"
        assert eval_cases["important_projects"]["passed"] is True
        assert eval_cases["older_relevant_work"]["selected_source_ids"][0] == "proj_legacy_reporting"
        assert eval_cases["older_relevant_work"]["passed"] is True
        assert eval_cases["skill_project_relationship"]["category"] == "graph_advantage"
        assert eval_cases["skill_project_relationship"]["expected_source_ids"] == ["proj_career_assistant"]
        assert eval_cases["skill_project_relationship"]["selected_source_types"][0] in {"project", "skill"}
        assert eval_cases["project_outcome_relationship"]["selected_source_ids"][0] == "proj_career_assistant"
        assert eval_cases["education_to_career_trajectory"]["selected_source_ids"][:3] == [
            "edu_state",
            "exp_archive",
            "exp_current",
        ]
        assert eval_body["category_results"]["graph_advantage"]["total"] == 3
        assert eval_body["category_results"]["graph_advantage"]["passed"] == 2
        assert eval_body["backend_summaries"]["postgres_pgvector"]["categories"]["graph_advantage"]["passed"] == 2
        assert eval_body["cases"][0]["question"]
        assert "actual_status" in eval_body["cases"][0]
        assert "expected_source_ids" in eval_body["cases"][0]
        assert "selected_source_ids" in eval_body["cases"][0]

        skills_answer = await client.post(
            "/api/v1/ask",
            json={"question": "What skills does Test Owner have?"},
            headers=headers,
        )
        assert skills_answer.status_code == 200
        assert skills_answer.json()["status"] == "SUPPORTED"
        assert skills_answer.json()["evidence"][0]["source_type"] == "skill"

        unsupported = await client.post(
            "/api/v1/ask",
            json={"question": "Can you write a pancake recipe for twelve people?"},
            headers=headers,
        )
        assert unsupported.status_code == 200
        assert unsupported.json()["status"] == "UNANSWERABLE"
        assert unsupported.json()["evidence"] == []
        assert "don't have enough information" in unsupported.json()["answer"].lower()

        changed_draft = {
            key: saved[key]
            for key in (
                "owner_name", "experiences", "projects", "skills", "education",
                "achievements", "personal_topics",
            )
        }
        changed_draft["projects"] = [
            {
                **saved["projects"][0],
                "outcome": "Changed draft-only outcome that should not be indexed yet.",
            }
        ]
        draft_update = await client.put(
            "/api/v1/profile/draft",
            json=changed_draft,
            headers=headers,
        )
        assert draft_update.status_code == 200
        draft_only_answer = await client.post(
            "/api/v1/ask",
            json={"question": "What did the career assistant project accomplish?"},
            headers=headers,
        )
        assert draft_only_answer.status_code == 200
        assert "Changed draft-only outcome" not in draft_only_answer.json()["answer"]
        assert draft_only_answer.json()["snapshot_version"] == 1

        await client.post("/api/v1/profile/publish", headers=headers)
        stale_status = await client.get("/api/v1/profile/index-status", headers=headers)
        assert stale_status.json()["published_version"] == 1
        assert stale_status.json()["candidate_version"] == 2
        assert stale_status.json()["indexed_version"] == 1
        assert stale_status.json()["is_stale"] is False

        reindexed = await client.post("/api/v1/profile/index", headers=headers)
        assert reindexed.status_code == 200
        assert reindexed.json()["published_version"] == 2
        assert reindexed.json()["candidate_version"] is None
        assert reindexed.json()["indexed_version"] == 2

        rollback = await client.post("/api/v1/profile/versions/1/activate", headers=headers)
        assert rollback.status_code == 200
        assert rollback.json()["published_version"] == 1
        assert rollback.json()["indexed_version"] == 1

        versions = await client.get("/api/v1/profile/versions", headers=headers)
        assert [(item["version"], item["publication_status"]) for item in versions.json()] == [
            (2, "superseded"),
            (1, "active"),
        ]
