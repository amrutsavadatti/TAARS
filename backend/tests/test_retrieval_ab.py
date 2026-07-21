from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


def _fresh_backend_modules() -> None:
    for name in list(sys.modules):
        if name == "backend" or name.startswith("backend."):
            del sys.modules[name]


def test_ab_assignment_is_stable_and_limited_to_retrieval_backends(monkeypatch):
    from backend.config import settings
    from backend.knowledge_backend import assigned_knowledge_backend

    monkeypatch.setattr(settings, "retrieval_backend", "ab")
    first = assigned_knowledge_backend("visitor-session-1").name
    second = assigned_knowledge_backend("visitor-session-1").name

    assert first == second
    assert first in {"postgres_pgvector", "cognee"}


@pytest.mark.asyncio
async def test_retrieval_eval_reports_side_by_side_backend_results(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'ab.db'}")
    monkeypatch.setenv("OWNER_NAME", "Test Owner")
    _fresh_backend_modules()

    database = importlib.import_module("backend.database")
    await database.create_tables()
    service = importlib.import_module("backend.profile_indexing_service")
    knowledge_backend = importlib.import_module("backend.knowledge_backend")

    cases = json.loads(
        (Path(__file__).resolve().parents[1] / "evals" / "retrieval_cases.json")
        .read_text(encoding="utf-8")
    )
    expected_by_question = {
        case["question"].rstrip(".?"): case
        for case in cases
    }

    class EvalBackend:
        def __init__(self, name: str, *, force_failure: bool = False) -> None:
            self.name = name
            self.version = f"{name}-v1"
            self.force_failure = force_failure

        async def retrieve_debug(self, db, owner_id: str, question: str, *, limit: int = 3):
            case = expected_by_question[question.rstrip(".?")]
            expected_source_ids = case.get("expected_source_ids") or ["source_ok"]
            expected_source_types = case.get("expected_source_types") or ["experience"]
            source_ids = ["wrong_source"] if self.force_failure else expected_source_ids
            source_type = expected_source_types[0] if expected_source_types else "experience"
            return knowledge_backend.RetrievalDebugResult(
                owner_name="Test Owner",
                snapshot_version=1,
                query_terms=[],
                expanded_terms=[],
                candidates=[
                    knowledge_backend.RetrievalDebugCandidate(
                        rank=index,
                        chunk_id=f"{self.name}_{source_id}",
                        source_type=source_type,
                        source_id=source_id,
                        title="Eval evidence",
                        quote="Eval quote.",
                        text="Eval text.",
                        metadata={},
                        vector_score=0.0,
                        lexical_overlap=1.0,
                        final_relevance=0.9,
                        selected=True,
                    )
                    for index, source_id in enumerate(source_ids, start=1)
                ],
            )

    pg_backend = EvalBackend("postgres_pgvector")
    cognee_backend = EvalBackend("cognee", force_failure=True)
    monkeypatch.setattr(service, "configured_knowledge_backend", lambda: pg_backend)
    monkeypatch.setattr(service, "comparison_knowledge_backends", lambda: [pg_backend, cognee_backend])

    async with database.get_db() as db:
        result = await service.run_retrieval_eval(db, "test_owner")

    assert set(result.backend_results) == {"postgres_pgvector", "cognee"}
    assert len(result.backend_results["postgres_pgvector"]) == result.total
    assert len(result.backend_results["cognee"]) == result.total
    assert all(item.passed for item in result.backend_results["postgres_pgvector"])
    assert any(not item.passed for item in result.backend_results["cognee"])


@pytest.mark.asyncio
async def test_cognee_backend_calls_isolated_worker(monkeypatch):
    from backend import knowledge_backend
    from backend.config import settings

    calls = []

    class FakeResponse:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    class FakeWorkerClient:
        async def index(self, dataset: str, documents: list[str], node_set: list[str]) -> None:
            calls.append(("index", dataset, documents, node_set))

        async def search(self, dataset: str, question: str, *, top_k: int):
            calls.append(("search", dataset, question, top_k))
            return [question]

    snapshot = SimpleNamespace(
        owner_id="owner_1",
        version=7,
        snapshot={
            "owner_name": "Test Owner",
            "projects": [
                {
                    "id": "proj_worker",
                    "name": "Worker project",
                    "summary": "Built a Cognee worker boundary for retrieval experiments.",
                    "outcome": "Kept Cognee dependencies isolated from the main app.",
                }
            ],
        },
    )

    async def fake_active_snapshot(db, owner_id: str):
        return snapshot

    monkeypatch.setattr(settings, "cognee_service_url", "http://worker.test")
    monkeypatch.setattr(settings, "cognee_request_timeout_seconds", 12.0)
    monkeypatch.setattr(knowledge_backend, "get_active_snapshot", fake_active_snapshot)
    knowledge_backend._COGNEE_INDEXED_DATASETS.clear()

    backend = knowledge_backend.CogneeKnowledgeBackend(worker_client=FakeWorkerClient())
    await backend.index_snapshot(None, snapshot)
    debug = await backend.retrieve_debug(
        None,
        "owner_1",
        "How did the Cognee worker boundary isolate dependencies?",
        limit=3,
    )

    assert calls[0][0] == "index"
    assert calls[1][0] == "search"
    assert debug.candidates[0].source_id == "proj_worker"
