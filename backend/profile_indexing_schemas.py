"""Schemas for published profile indexing and evidenced answers."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AnswerStatus = Literal["SUPPORTED", "PARTIAL", "UNANSWERABLE"]


class ProfileIndexChunkResponse(BaseModel):
    id: str
    source_type: str
    source_id: str
    title: str


class ProfileIndexStatusResponse(BaseModel):
    owner_id: str
    published_version: int | None
    candidate_version: int | None
    indexed_version: int | None
    indexed_backend_version: str | None
    indexed_at: str | None
    chunk_count: int
    is_stale: bool
    requested_embedding_provider: str | None
    actual_embedding_provider: str | None
    embedding_model: str | None
    embedding_fallback_used: bool
    last_embedding_error: str | None


class ProfileIndexResponse(ProfileIndexStatusResponse):
    chunks: list[ProfileIndexChunkResponse]


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class RetrievalDebugRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    limit: int = Field(default=5, ge=1, le=25)


class AnswerEvidence(BaseModel):
    source_type: str
    source_id: str
    title: str
    quote: str


class AnswerMetadata(BaseModel):
    status: AnswerStatus
    evidence: list[AnswerEvidence]
    snapshot_version: int
    knowledge_backend: str
    knowledge_backend_version: str
    unsupported_questions: list[str] = Field(default_factory=list)
    retrieval_experiment: dict = Field(default_factory=dict)


class AskResponse(AnswerMetadata):
    answer: str


class RetrievalDebugCandidateResponse(BaseModel):
    rank: int
    chunk_id: str
    source_type: str
    source_id: str
    title: str
    quote: str
    vector_score: float
    lexical_overlap: float
    final_relevance: float
    selected: bool
    metadata: dict


class RetrievalDebugSubquestionResponse(BaseModel):
    text: str
    allowed: bool
    domain: str
    reason: str


class RetrievalDebugResponse(BaseModel):
    question: str
    answer_status: AnswerStatus
    snapshot_version: int
    knowledge_backend: str
    knowledge_backend_version: str
    planned_subquestions: list[RetrievalDebugSubquestionResponse]
    unsupported_questions: list[str] = Field(default_factory=list)
    query_terms: list[str]
    expanded_terms: list[str]
    selected_evidence: list[AnswerEvidence]
    candidates: list[RetrievalDebugCandidateResponse]


class RetrievalEvalCaseResponse(BaseModel):
    id: str
    category: str
    question: str
    expected_status: AnswerStatus
    actual_status: AnswerStatus
    expected_source_ids: list[str]
    selected_source_ids: list[str]
    expected_source_types: list[str]
    selected_source_types: list[str]
    top_candidate_title: str | None
    top_candidate_source_type: str | None
    top_candidate_relevance: float | None
    selected_evidence: list[AnswerEvidence]
    passed: bool


class RetrievalEvalBackendCaseResponse(BaseModel):
    backend_name: str
    backend_version: str
    category: str
    passed: bool
    actual_status: AnswerStatus | str
    selected_source_ids: list[str]
    selected_source_types: list[str]
    top_candidate_title: str | None
    top_candidate_source_type: str | None
    top_candidate_relevance: float | None
    latency_ms: float | None = None
    error: str | None = None


class RetrievalEvalCategorySummary(BaseModel):
    category: str
    total: int
    passed: int
    failed: int
    pass_rate: float


class RetrievalEvalBackendSummary(BaseModel):
    backend_name: str
    backend_version: str
    total: int
    passed: int
    failed: int
    pass_rate: float
    errors: int
    average_latency_ms: float | None = None
    categories: dict[str, RetrievalEvalCategorySummary] = Field(default_factory=dict)


class RetrievalEvalResponse(BaseModel):
    total: int
    passed: int
    failed: int
    pass_rate: float
    failed_case_ids: list[str]
    cases: list[RetrievalEvalCaseResponse]
    backend_results: dict[str, list[RetrievalEvalBackendCaseResponse]] = Field(default_factory=dict)
    category_results: dict[str, RetrievalEvalCategorySummary] = Field(default_factory=dict)
    backend_summaries: dict[str, RetrievalEvalBackendSummary] = Field(default_factory=dict)
