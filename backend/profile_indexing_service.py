"""Application facade for published-profile indexing and evidenced answers."""

from __future__ import annotations

import json
from pathlib import Path
from time import perf_counter
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from backend.answer_engine import AnswerEngine
from backend.config import settings
from backend.knowledge_backend import (
    build_profile_chunks,
    comparison_knowledge_backends,
    cosine_similarity,
    embed_text,
    configured_knowledge_backend,
    meaningful_tokens,
    query_terms,
)
from backend.profile_indexing_schemas import (
    AnswerEvidence,
    AnswerStatus,
    AskResponse,
    ProfileIndexStatusResponse,
    RetrievalDebugCandidateResponse,
    RetrievalDebugResponse,
    RetrievalDebugSubquestionResponse,
    RetrievalEvalBackendCaseResponse,
    RetrievalEvalBackendSummary,
    RetrievalEvalCaseResponse,
    RetrievalEvalCategorySummary,
    RetrievalEvalResponse,
)
from backend.models import QuestionPlanLog
from backend.question_planner import DEFAULT_QUESTION_PLANNER
from backend.profile_service import (
    activate_snapshot,
    get_active_snapshot,
    get_candidate_snapshot,
    get_snapshot_version,
)


async def get_index_status(db: AsyncSession, owner_id: str) -> ProfileIndexStatusResponse:
    return await configured_knowledge_backend().status(db, owner_id)


async def index_and_activate_profile(
    db: AsyncSession, owner_id: str, version: int | None = None
):
    if version is not None:
        target = await get_snapshot_version(db, owner_id, version)
    else:
        target = await get_candidate_snapshot(db, owner_id) or await get_active_snapshot(db, owner_id)
    if target is None:
        raise ValueError("Publish a profile candidate before indexing.")

    chunks = []
    for backend in comparison_knowledge_backends():
        indexed_chunks = await backend.index_snapshot(db, target)
        if backend.name == "postgres_pgvector":
            chunks = indexed_chunks
    await activate_snapshot(db, target)
    await db.commit()
    return await get_index_status(db, owner_id), chunks


async def answer_question(db: AsyncSession, owner_id: str, question: str) -> AskResponse:
    engine = AnswerEngine(knowledge_backend=configured_knowledge_backend())
    return await engine.answer(await engine.plan(db, owner_id, question))


def _answer_status_from_relevance(relevances: list[float]) -> AnswerStatus:
    if not relevances or relevances[0] < settings.profile_partial_threshold:
        return "UNANSWERABLE"
    return "SUPPORTED" if relevances[0] >= settings.profile_supported_threshold else "PARTIAL"


def _planned_subquestion_response(question_plan) -> list[RetrievalDebugSubquestionResponse]:
    return [
        RetrievalDebugSubquestionResponse(
            text=item.text,
            allowed=item.allowed,
            domain=item.domain,
            reason=item.reason,
        )
        for item in question_plan.subquestions
    ]


def _planned_subquestion_log(question_plan) -> list[dict]:
    return [
        {
            "text": item.text,
            "allowed": item.allowed,
            "domain": item.domain,
            "reason": item.reason,
        }
        for item in question_plan.subquestions
    ]


async def _record_question_plan_log(db: AsyncSession, owner_id: str, question: str, question_plan, source: str) -> None:
    db.add(
        QuestionPlanLog(
            id=f"question_plan_{uuid.uuid4().hex}",
            owner_id=owner_id,
            source=source,
            question=question,
            planned_subquestions=_planned_subquestion_log(question_plan),
        )
    )
    await db.flush()


def _source_matches(
    expected_status: AnswerStatus,
    selected_source_ids: list[str],
    expected_source_ids: list[str],
    selected_source_types: list[str],
    expected_source_types: list[str],
) -> bool:
    if expected_status == "UNANSWERABLE":
        return not selected_source_ids
    if expected_source_ids:
        return selected_source_ids[:len(expected_source_ids)] == expected_source_ids
    return bool(set(expected_source_types) & set(selected_source_types))


def _eval_case_passed(
    actual_status: AnswerStatus,
    expected_status: AnswerStatus,
    selected_source_ids: list[str],
    expected_source_ids: list[str],
    selected_source_types: list[str],
    expected_source_types: list[str],
) -> bool:
    return actual_status == expected_status and _source_matches(
        expected_status,
        selected_source_ids,
        expected_source_ids,
        selected_source_types,
        expected_source_types,
    )


def _category_summary(category: str, cases: list) -> RetrievalEvalCategorySummary:
    passed = sum(1 for item in cases if item.passed)
    return RetrievalEvalCategorySummary(
        category=category,
        total=len(cases),
        passed=passed,
        failed=len(cases) - passed,
        pass_rate=round(passed / len(cases), 4) if cases else 0.0,
    )


def _category_summaries(cases: list) -> dict[str, RetrievalEvalCategorySummary]:
    grouped: dict[str, list] = {}
    for item in cases:
        grouped.setdefault(item.category, []).append(item)
    return {
        category: _category_summary(category, category_cases)
        for category, category_cases in sorted(grouped.items())
    }


def _backend_summary(
    backend_name: str, cases: list[RetrievalEvalBackendCaseResponse]
) -> RetrievalEvalBackendSummary:
    passed = sum(1 for item in cases if item.passed)
    latencies = [
        item.latency_ms
        for item in cases
        if item.latency_ms is not None and item.error is None
    ]
    backend_version = cases[0].backend_version if cases else ""
    return RetrievalEvalBackendSummary(
        backend_name=backend_name,
        backend_version=backend_version,
        total=len(cases),
        passed=passed,
        failed=len(cases) - passed,
        pass_rate=round(passed / len(cases), 4) if cases else 0.0,
        errors=sum(1 for item in cases if item.error),
        average_latency_ms=round(sum(latencies) / len(latencies), 2) if latencies else None,
        categories=_category_summaries(cases),
    )


async def debug_retrieval(
    db: AsyncSession, owner_id: str, question: str, *, limit: int, backend_name: str | None = None
) -> RetrievalDebugResponse:
    backend = (
        configured_knowledge_backend()
        if backend_name is None
        else next(item for item in comparison_knowledge_backends() if item.name == backend_name)
    )
    question_plan = await DEFAULT_QUESTION_PLANNER.plan(question)
    await _record_question_plan_log(db, owner_id, question, question_plan, "retrieval_debug")
    await db.commit()
    planned_subquestions = _planned_subquestion_response(question_plan)
    if not question_plan.allowed:
        return RetrievalDebugResponse(
            question=question,
            answer_status="UNANSWERABLE",
            snapshot_version=0,
            knowledge_backend=backend.name,
            knowledge_backend_version=backend.version,
            planned_subquestions=planned_subquestions,
            unsupported_questions=[item.text for item in question_plan.disallowed],
            query_terms=sorted(query_terms(question)),
            expanded_terms=sorted(meaningful_tokens(question)),
            selected_evidence=[],
            candidates=[],
        )

    debug_results = []
    unsupported_questions = [item.text for item in question_plan.disallowed]
    has_partial_allowed_subquestion = False
    for subquestion in question_plan.allowed:
        debug = await backend.retrieve_debug(
            db, owner_id, subquestion.text, limit=limit
        )
        debug_results.append(debug)
        relevances = [candidate.final_relevance for candidate in debug.candidates]
        subquestion_status = _answer_status_from_relevance(relevances)
        if subquestion_status == "UNANSWERABLE":
            unsupported_questions.append(subquestion.text)
        elif subquestion_status == "PARTIAL":
            has_partial_allowed_subquestion = True
            unsupported_questions.append(subquestion.text)

    snapshot_version = debug_results[-1].snapshot_version if debug_results else 0
    candidates_by_id = {}
    for debug in debug_results:
        for candidate in debug.candidates:
            existing = candidates_by_id.get(candidate.chunk_id)
            if existing is None or candidate.final_relevance > existing.final_relevance:
                candidates_by_id[candidate.chunk_id] = candidate

    candidates = list(candidates_by_id.values())
    status = _answer_status_from_relevance(
        [candidate.final_relevance for candidate in candidates]
    )
    if status == "SUPPORTED" and (unsupported_questions or has_partial_allowed_subquestion):
        status = "PARTIAL"
    selected = [
        candidate
        for index, candidate in enumerate(candidates, start=1)
        if index <= limit
        and candidate.final_relevance >= settings.profile_partial_threshold
        and status != "UNANSWERABLE"
    ]
    all_query_terms = sorted({term for debug in debug_results for term in debug.query_terms})
    all_expanded_terms = sorted({term for debug in debug_results for term in debug.expanded_terms})
    return RetrievalDebugResponse(
        question=question,
        answer_status=status,
        snapshot_version=snapshot_version,
        knowledge_backend=backend.name,
        knowledge_backend_version=backend.version,
        planned_subquestions=planned_subquestions,
        unsupported_questions=unsupported_questions,
        query_terms=all_query_terms,
        expanded_terms=all_expanded_terms,
        selected_evidence=[
            AnswerEvidence(
                source_type=candidate.source_type,
                source_id=candidate.source_id,
                title=candidate.title,
                quote=candidate.quote,
            )
            for candidate in selected
        ],
        candidates=[
            RetrievalDebugCandidateResponse(
                rank=index,
                chunk_id=candidate.chunk_id,
                source_type=candidate.source_type,
                source_id=candidate.source_id,
                title=candidate.title,
                quote=candidate.quote,
                vector_score=candidate.vector_score,
                lexical_overlap=candidate.lexical_overlap,
                final_relevance=candidate.final_relevance,
                selected=candidate in selected,
                metadata=candidate.metadata,
            )
            for index, candidate in enumerate(candidates, start=1)
        ],
    )


async def _debug_retrieval_for_eval(
    db: AsyncSession,
    owner_id: str,
    question: str,
    *,
    limit: int,
    backend,
) -> tuple[RetrievalDebugResponse, float]:
    question_plan = await DEFAULT_QUESTION_PLANNER.plan(question)
    planned_subquestions = _planned_subquestion_response(question_plan)
    if not question_plan.allowed:
        return (
            RetrievalDebugResponse(
                question=question,
                answer_status="UNANSWERABLE",
                snapshot_version=0,
                knowledge_backend=backend.name,
                knowledge_backend_version=backend.version,
                planned_subquestions=planned_subquestions,
                unsupported_questions=[item.text for item in question_plan.disallowed],
                query_terms=sorted(query_terms(question)),
                expanded_terms=sorted(meaningful_tokens(question)),
                selected_evidence=[],
                candidates=[],
            ),
            0.0,
        )

    debug_results = []
    unsupported_questions = [item.text for item in question_plan.disallowed]
    has_partial_allowed_subquestion = False
    latency_ms = 0.0
    for subquestion in question_plan.allowed:
        started_at = perf_counter()
        debug = await backend.retrieve_debug(db, owner_id, subquestion.text, limit=limit)
        latency_ms += (perf_counter() - started_at) * 1000
        debug_results.append(debug)
        relevances = [candidate.final_relevance for candidate in debug.candidates]
        subquestion_status = _answer_status_from_relevance(relevances)
        if subquestion_status == "UNANSWERABLE":
            unsupported_questions.append(subquestion.text)
        elif subquestion_status == "PARTIAL":
            has_partial_allowed_subquestion = True
            unsupported_questions.append(subquestion.text)

    snapshot_version = debug_results[-1].snapshot_version if debug_results else 0
    candidates_by_id = {}
    for debug in debug_results:
        for candidate in debug.candidates:
            existing = candidates_by_id.get(candidate.chunk_id)
            if existing is None or candidate.final_relevance > existing.final_relevance:
                candidates_by_id[candidate.chunk_id] = candidate

    candidates = list(candidates_by_id.values())
    status = _answer_status_from_relevance(
        [candidate.final_relevance for candidate in candidates]
    )
    if status == "SUPPORTED" and (unsupported_questions or has_partial_allowed_subquestion):
        status = "PARTIAL"
    selected = [
        candidate
        for index, candidate in enumerate(candidates, start=1)
        if index <= limit
        and candidate.final_relevance >= settings.profile_partial_threshold
        and status != "UNANSWERABLE"
    ]
    return (
        RetrievalDebugResponse(
            question=question,
            answer_status=status,
            snapshot_version=snapshot_version,
            knowledge_backend=backend.name,
            knowledge_backend_version=backend.version,
            planned_subquestions=planned_subquestions,
            unsupported_questions=unsupported_questions,
            query_terms=sorted({term for debug in debug_results for term in debug.query_terms}),
            expanded_terms=sorted({term for debug in debug_results for term in debug.expanded_terms}),
            selected_evidence=[
                AnswerEvidence(
                    source_type=candidate.source_type,
                    source_id=candidate.source_id,
                    title=candidate.title,
                    quote=candidate.quote,
                )
                for candidate in selected
            ],
            candidates=[
                RetrievalDebugCandidateResponse(
                    rank=index,
                    chunk_id=candidate.chunk_id,
                    source_type=candidate.source_type,
                    source_id=candidate.source_id,
                    title=candidate.title,
                    quote=candidate.quote,
                    vector_score=candidate.vector_score,
                    lexical_overlap=candidate.lexical_overlap,
                    final_relevance=candidate.final_relevance,
                    selected=candidate in selected,
                    metadata=candidate.metadata,
                )
                for index, candidate in enumerate(candidates, start=1)
            ],
        ),
        round(latency_ms, 2),
    )


async def run_retrieval_eval(db: AsyncSession, owner_id: str) -> RetrievalEvalResponse:
    cases_path = Path(__file__).resolve().parent / "evals" / "retrieval_cases.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    results: list[RetrievalEvalCaseResponse] = []
    backend_results: dict[str, list[RetrievalEvalBackendCaseResponse]] = {}
    for case in cases:
        category = case.get("category", "general")
        debug = await debug_retrieval(db, owner_id, case["question"], limit=5)
        expected_source_ids = list(case.get("expected_source_ids", []))
        selected_source_ids = [item.source_id for item in debug.selected_evidence]
        expected_source_types = list(case.get("expected_source_types", []))
        selected_source_types = [item.source_type for item in debug.selected_evidence]
        expected_status = case["expected_status"]
        passed = _eval_case_passed(
            debug.answer_status,
            expected_status,
            selected_source_ids,
            expected_source_ids,
            selected_source_types,
            expected_source_types,
        )
        top_candidate = debug.candidates[0] if debug.candidates else None
        results.append(
            RetrievalEvalCaseResponse(
                id=case["id"],
                category=category,
                question=case["question"],
                expected_status=expected_status,
                actual_status=debug.answer_status,
                expected_source_ids=expected_source_ids,
                selected_source_ids=selected_source_ids,
                expected_source_types=expected_source_types,
                selected_source_types=selected_source_types,
                top_candidate_title=top_candidate.title if top_candidate else None,
                top_candidate_source_type=top_candidate.source_type if top_candidate else None,
                top_candidate_relevance=top_candidate.final_relevance if top_candidate else None,
                selected_evidence=debug.selected_evidence,
                passed=passed,
            )
        )
        for backend in comparison_knowledge_backends():
            try:
                backend_debug, latency_ms = await _debug_retrieval_for_eval(
                    db,
                    owner_id,
                    case["question"],
                    limit=5,
                    backend=backend,
                )
                backend_selected_source_ids = [item.source_id for item in backend_debug.selected_evidence]
                backend_selected_source_types = [item.source_type for item in backend_debug.selected_evidence]
                backend_passed = _eval_case_passed(
                    backend_debug.answer_status,
                    expected_status,
                    backend_selected_source_ids,
                    expected_source_ids,
                    backend_selected_source_types,
                    expected_source_types,
                )
                backend_top_candidate = backend_debug.candidates[0] if backend_debug.candidates else None
                backend_results.setdefault(backend.name, []).append(
                    RetrievalEvalBackendCaseResponse(
                        backend_name=backend.name,
                        backend_version=backend.version,
                        category=category,
                        passed=backend_passed,
                        actual_status=backend_debug.answer_status,
                        selected_source_ids=backend_selected_source_ids,
                        selected_source_types=backend_selected_source_types,
                        top_candidate_title=backend_top_candidate.title if backend_top_candidate else None,
                        top_candidate_source_type=backend_top_candidate.source_type if backend_top_candidate else None,
                        top_candidate_relevance=backend_top_candidate.final_relevance if backend_top_candidate else None,
                        latency_ms=latency_ms,
                    )
                )
            except Exception as exc:
                backend_results.setdefault(backend.name, []).append(
                    RetrievalEvalBackendCaseResponse(
                        backend_name=backend.name,
                        backend_version=backend.version,
                        category=category,
                        passed=False,
                        actual_status="ERROR",
                        selected_source_ids=[],
                        selected_source_types=[],
                        top_candidate_title=None,
                        top_candidate_source_type=None,
                        top_candidate_relevance=None,
                        latency_ms=None,
                        error=str(exc)[:500],
                    )
                )
    passed = sum(1 for item in results if item.passed)
    failed_case_ids = [item.id for item in results if not item.passed]
    return RetrievalEvalResponse(
        total=len(results),
        passed=passed,
        failed=len(results) - passed,
        pass_rate=round(passed / len(results), 4) if results else 0.0,
        failed_case_ids=failed_case_ids,
        cases=results,
        backend_results=backend_results,
        category_results=_category_summaries(results),
        backend_summaries={
            backend_name: _backend_summary(backend_name, backend_cases)
            for backend_name, backend_cases in sorted(backend_results.items())
        },
    )


__all__ = [
    "answer_question",
    "build_profile_chunks",
    "cosine_similarity",
    "debug_retrieval",
    "embed_text",
    "get_index_status",
    "index_and_activate_profile",
    "run_retrieval_eval",
]
