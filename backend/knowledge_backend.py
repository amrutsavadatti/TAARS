"""Published-profile indexing and retrieval adapter contract."""

from __future__ import annotations

import hashlib
import math
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Protocol

import httpx
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import settings
from backend.models import ProfileIndexChunk, ProfileIndexState, PublishedProfileSnapshot
from backend.profile_indexing_schemas import ProfileIndexStatusResponse
from backend.profile_service import get_active_snapshot, get_candidate_snapshot

EMBEDDING_DIMENSION = 384
TOKEN_RE = re.compile(r"[a-zA-Z0-9+#.]+")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
PASSAGE_SENTENCE_COUNT = 2
PASSAGE_TOKEN_THRESHOLD = 36
QUESTION_STOP_WORDS = {
    "a", "about", "an", "and", "are", "can", "did", "do", "does", "for", "have",
    "he", "her", "his", "i", "in", "is", "me", "of", "on", "owner", "she", "tell",
    "that", "the", "their", "they", "to", "what", "when", "where", "which", "who", "with",
}
CHRONOLOGY_TERMS = {
    "before", "career", "chronology", "evolution", "evolve", "evolved", "history",
    "journey", "path", "timeline", "trajectory", "walk",
}
BROAD_SUMMARY_TERMS = {
    "background", "best", "featured", "first", "important", "overview", "summary",
    "should",
}
CHRONOLOGY_SOURCE_ORDER = {"education": 0, "experience": 1}
BROAD_SOURCE_ORDER = {
    "experience": 0,
    "project": 1,
    "achievement": 2,
    "skill": 3,
    "education": 4,
    "certification": 5,
    "personal_topic": 6,
}
SOURCE_TYPE_HINTS = {
    "skill": {"skill", "skills", "technology", "technologies", "tech", "stack", "tool", "tools"},
    "project": {"project", "projects", "built", "build", "created", "shipped"},
    "experience": {"experience", "work", "job", "role", "career", "current", "present", "today"},
    "education": {"education", "study", "school", "university", "degree"},
    "certification": {"certification", "certifications", "certified", "credential"},
    "achievement": {"achievement", "achievements", "award", "awards", "recognized"},
    "personal_topic": {"interest", "interests", "hobby", "hobbies"},
}
QUERY_ALIASES = {
    "career": {"experience", "role", "work"},
    "job": {"experience", "role", "work"},
    "occupation": {"experience", "role", "work"},
    "work": {"experience", "project", "role"},
    "study": {"education", "credential", "university"},
    "school": {"education", "university"},
    "built": {"build", "project", "contribution"},
    "technology": {"technologies", "skill"},
    "tech": {"technologies", "skill"},
    "skills": {"skill"},
    "projects": {"project"},
    "experiences": {"experience"},
    "achievements": {"achievement"},
    "certifications": {"certification", "credential"},
    "certified": {"certification", "credential"},
    "interests": {"personal_topic"},
}


@dataclass(frozen=True)
class ProfileChunk:
    source_type: str
    source_id: str
    title: str
    quote: str
    text: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class EvidenceCandidate:
    chunk_id: str
    source_type: str
    source_id: str
    title: str
    quote: str
    text: str
    metadata: dict[str, Any]
    relevance: float


@dataclass(frozen=True)
class RetrievalResult:
    owner_name: str
    snapshot_version: int
    candidates: list[EvidenceCandidate]


@dataclass(frozen=True)
class RetrievalDebugCandidate:
    rank: int
    chunk_id: str
    source_type: str
    source_id: str
    title: str
    quote: str
    text: str
    metadata: dict[str, Any]
    vector_score: float
    lexical_overlap: float
    final_relevance: float
    selected: bool


@dataclass(frozen=True)
class RetrievalDebugResult:
    owner_name: str
    snapshot_version: int
    query_terms: list[str]
    expanded_terms: list[str]
    candidates: list[RetrievalDebugCandidate]


class QueryIntent(Enum):
    TARGETED = "targeted"
    CHRONOLOGY = "chronology"
    BROAD_SUMMARY = "broad_summary"


@dataclass(frozen=True)
class ScoredRow:
    row: dict[str, Any]
    vector_score: float
    lexical_overlap: float
    final_relevance: float


class KnowledgeBackend(Protocol):
    name: str
    version: str

    async def status(self, db: AsyncSession, owner_id: str) -> ProfileIndexStatusResponse: ...

    async def index_snapshot(
        self, db: AsyncSession, snapshot: PublishedProfileSnapshot
    ) -> list[ProfileIndexChunk]: ...

    async def retrieve(
        self, db: AsyncSession, owner_id: str, question: str, *, limit: int = 3
    ) -> RetrievalResult: ...

    async def retrieve_debug(
        self, db: AsyncSession, owner_id: str, question: str, *, limit: int = 3
    ) -> RetrievalDebugResult: ...


def tokens(value: str) -> list[str]:
    return [match.group(0).lower() for match in TOKEN_RE.finditer(value)]


def query_terms(value: str) -> set[str]:
    return {token for token in tokens(value) if token not in QUESTION_STOP_WORDS and len(token) > 1}


def meaningful_tokens(value: str) -> set[str]:
    base = query_terms(value)
    expanded = set(base)
    for token in base:
        expanded.update(QUERY_ALIASES.get(token, set()))
    return expanded


def _question_has_source_type_hint(question_terms: set[str]) -> bool:
    return any(question_terms & hint_terms for hint_terms in SOURCE_TYPE_HINTS.values())


def _query_intent(question: str) -> QueryIntent:
    question_token_set = query_terms(question)
    question_text = " ".join(tokens(question))
    if (
        question_token_set & CHRONOLOGY_TERMS
        or "walk me through" in question_text
        or "over time" in question_text
    ):
        return QueryIntent.CHRONOLOGY
    if _question_has_source_type_hint(question_token_set):
        return QueryIntent.TARGETED
    if (
        question_token_set & BROAD_SUMMARY_TERMS
        or "what should" in question_text
        or "should i know" in question_text
        or "best known" in question_text
        or "tell me about" in question_text
        or "look at first" in question_text
    ):
        return QueryIntent.BROAD_SUMMARY
    return QueryIntent.TARGETED


def embed_text(value: str) -> list[float]:
    """Build a deterministic normalized feature vector for the local MVP."""
    vector = [0.0] * EMBEDDING_DIMENSION
    for token in meaningful_tokens(value):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % EMBEDDING_DIMENSION
        vector[index] += 1.0 if digest[4] % 2 == 0 else -1.0

    norm = math.sqrt(sum(component * component for component in vector))
    return [round(component / norm, 8) for component in vector] if norm else vector


class EmbeddingProvider(Protocol):
    name: str
    dimension: int

    async def embed(self, value: str) -> list[float]: ...


class HashEmbeddingProvider:
    """Deterministic local fallback used when no embedding API key is configured."""

    name = "hash"
    dimension = EMBEDDING_DIMENSION
    fallback_used = False
    last_error: str | None = None

    async def embed(self, value: str) -> list[float]:
        return embed_text(value)


class OpenAIEmbeddingProvider:
    """OpenAI embeddings provider constrained to the pgvector schema dimension."""

    name = "openai"
    dimension = EMBEDDING_DIMENSION

    def __init__(self) -> None:
        self.fallback_used = False
        self.last_error: str | None = None

    async def embed(self, value: str) -> list[float]:
        from openai import AsyncOpenAI

        try:
            response = await AsyncOpenAI(api_key=settings.llm_api_key).embeddings.create(
                model=settings.embedding_model,
                input=value,
                dimensions=self.dimension,
            )
            return [round(float(component), 8) for component in response.data[0].embedding]
        except Exception as exc:
            self.fallback_used = True
            self.last_error = str(exc)[:500]
            return await HashEmbeddingProvider().embed(value)


def configured_embedding_provider() -> EmbeddingProvider:
    if settings.embedding_provider == "openai" and settings.llm_api_key and not settings.llm_api_key.startswith("sk-..."):
        return OpenAIEmbeddingProvider()
    return HashEmbeddingProvider()


def cosine_similarity(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right)) if left and right else 0.0


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _join(parts: list[str]) -> str:
    return " ".join(part for part in parts if part)


def _int_value(value: Any, default: int = 99) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _date_range(item: dict[str, Any]) -> str:
    start = (
        f"{item.get('start_month')}/{item.get('start_year')}"
        if item.get("start_month") and item.get("start_year")
        else ""
    )
    end = "Present" if item.get("is_current") else (
        f"{item.get('end_month')}/{item.get('end_year')}"
        if item.get("end_month") and item.get("end_year")
        else ""
    )
    return " - ".join(part for part in (start, end) if part)


def _currentness_label(item: dict[str, Any]) -> str:
    return "current role present" if item.get("is_current") else "past role"


def _passage_quotes(quote: str) -> list[str]:
    sentence_parts = [part.strip() for part in SENTENCE_RE.split(quote) if part.strip()]
    if len(tokens(quote)) <= PASSAGE_TOKEN_THRESHOLD and len(sentence_parts) <= PASSAGE_SENTENCE_COUNT:
        return [quote]
    if len(sentence_parts) <= 1:
        token_parts = quote.split()
        return [
            " ".join(token_parts[index:index + PASSAGE_TOKEN_THRESHOLD])
            for index in range(0, len(token_parts), PASSAGE_TOKEN_THRESHOLD)
        ]

    passages = []
    for index in range(0, len(sentence_parts), PASSAGE_SENTENCE_COUNT):
        passages.append(" ".join(sentence_parts[index:index + PASSAGE_SENTENCE_COUNT]))
    return passages


def _chunks(
    source_type: str,
    source_id: Any,
    title: str,
    quote: str,
    metadata: dict[str, Any] | None = None,
    prefix: str = "",
) -> list[ProfileChunk]:
    source_id_value = _clean(source_id)
    base_metadata = {**(metadata or {}), "source_record_id": source_id_value}
    chunks = []
    passages = _passage_quotes(quote)
    for passage_index, passage_quote in enumerate(passages):
        text_value = _join([source_type, title, prefix, passage_quote])
        chunks.append(
            ProfileChunk(
                source_type=source_type,
                source_id=source_id_value,
                title=title,
                quote=passage_quote,
                text=text_value,
                metadata={
                    **base_metadata,
                    "passage_index": passage_index,
                    "passage_count": len(passages),
                },
            )
        )
    return chunks


def _record_metadata(item: dict[str, Any], extra: dict[str, Any] | None = None) -> dict[str, Any]:
    metadata = {
        "display_order": item.get("display_order"),
        "answer_priority": item.get("answer_priority"),
        "featured": bool(item.get("featured")),
        "is_current": bool(item.get("is_current")),
        "visibility": item.get("visibility", "public"),
    }
    if extra:
        metadata.update(extra)
    return metadata


def _is_public(item: dict[str, Any]) -> bool:
    return item.get("visibility", "public") == "public"


def build_profile_chunks(snapshot: dict[str, Any]) -> list[ProfileChunk]:
    chunks: list[ProfileChunk] = []
    for item in snapshot.get("experiences", []):
        if not _is_public(item):
            continue
        title = _join([
            _clean(item.get("role")),
            f"at {_clean(item.get('organization'))}" if item.get("organization") else "",
        ])
        chunks.extend(_chunks(
            "experience", item.get("id"), title,
            _join([_clean(item.get("summary")), _clean(item.get("outcome"))]),
            _record_metadata(item, {
                "date_range": _date_range(item),
                "start_year": item.get("start_year"),
                "start_month": item.get("start_month"),
                "end_year": item.get("end_year"),
                "end_month": item.get("end_month"),
            }), _join([_date_range(item), _currentness_label(item)]),
        ))

    for item in snapshot.get("projects", []):
        if not _is_public(item):
            continue
        technologies = item.get("technologies", [])
        description = _clean(item.get("summary")) or _join([
            _clean(item.get("problem")),
            _clean(item.get("contribution")),
        ])
        chunks.extend(_chunks(
            "project", item.get("id"), _clean(item.get("name")),
            _join([
                description, _clean(item.get("outcome")), _clean(item.get("measurable_impact")),
                " ".join(technologies),
            ]),
            _record_metadata(item, {
                "date_range": _date_range(item),
                "technologies": technologies,
                "start_year": item.get("start_year"),
                "start_month": item.get("start_month"),
                "end_year": item.get("end_year"),
                "end_month": item.get("end_month"),
            }), _date_range(item),
        ))

    for item in snapshot.get("skills", []):
        if not _is_public(item):
            continue
        chunks.extend(_chunks(
            "skill", item.get("id"), _clean(item.get("name")),
            _join([
                _clean(item.get("category")), " ".join(item.get("aliases", [])),
                _clean(item.get("context")), _clean(item.get("evidence")),
            ]),
            _record_metadata(item, {"category": item.get("category")}),
        ))

    for item in snapshot.get("education", []):
        if not _is_public(item):
            continue
        title = _join([
            _clean(item.get("credential")), _clean(item.get("field")),
            f"at {_clean(item.get('institution'))}" if item.get("institution") else "",
        ])
        chunks.extend(_chunks(
            "education", item.get("id"), title,
            _join([_clean(item.get("summary")), _clean(item.get("outcome"))]),
            _record_metadata(item, {
                "date_range": _date_range(item),
                "start_year": item.get("start_year"),
                "start_month": item.get("start_month"),
                "end_year": item.get("end_year"),
                "end_month": item.get("end_month"),
            }), _date_range(item),
        ))

    for item in snapshot.get("certifications", []):
        if not _is_public(item):
            continue
        title = _join([
            _clean(item.get("name")),
            f"from {_clean(item.get('issuer'))}" if item.get("issuer") else "",
        ])
        date = (
            f"{item.get('issue_month')}/{item.get('issue_year')}"
            if item.get("issue_month") and item.get("issue_year")
            else str(item.get("issue_year") or "")
        )
        chunks.extend(_chunks(
            "certification", item.get("id"), title,
            _join([_clean(item.get("summary")), _clean(item.get("evidence"))]),
            _record_metadata(item, {"issuer": item.get("issuer"), "issue_date": date}), date,
        ))

    for item in snapshot.get("achievements", []):
        if not _is_public(item):
            continue
        chunks.extend(_chunks(
            "achievement", item.get("id"), _clean(item.get("title")),
            _join([_clean(item.get("summary")), _clean(item.get("outcome"))]),
            _record_metadata(item, {"month": item.get("month"), "year": item.get("year")}),
        ))

    for item in snapshot.get("personal_topics", []):
        if not item.get("approved"):
            continue
        chunks.extend(_chunks(
            "personal_topic", item.get("id"), _clean(item.get("category")),
            _clean(item.get("detail")), _record_metadata(item, {"approved": True}),
        ))

    return [chunk for chunk in chunks if chunk.source_id and chunk.title and chunk.quote]


def _vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.8f}" for value in vector) + "]"


def _source_type_boost(question_terms: set[str], source_type: str) -> float:
    if question_terms & CHRONOLOGY_TERMS and source_type in CHRONOLOGY_SOURCE_ORDER:
        return 0.22
    hinted_types = {
        candidate_type
        for candidate_type, hint_terms in SOURCE_TYPE_HINTS.items()
        if question_terms & hint_terms
    }
    if not hinted_types:
        return 0.0
    if source_type in hinted_types:
        return 0.16
    if source_type == "project" and "skill" in hinted_types:
        return 0.04
    if source_type == "experience" and hinted_types & {"skill", "project"}:
        return 0.03
    return -0.04


def _ranking_signal_boost(question_terms: set[str], metadata: dict[str, Any]) -> float:
    boost = 0.0
    if question_terms & {"current", "present", "today"}:
        boost += 0.3 if metadata.get("is_current") else -0.1
    if question_terms & BROAD_SUMMARY_TERMS:
        boost += 0.12 if metadata.get("featured") else 0.0
        priority = _int_value(metadata.get("answer_priority"))
        display_order = _int_value(metadata.get("display_order"))
        boost += max(0.0, 0.09 - (0.015 * min(priority, 6)))
        boost += max(0.0, 0.04 - (0.006 * min(display_order, 6)))
    if metadata.get("featured"):
        boost += 0.025

    priority = _int_value(metadata.get("answer_priority"))
    display_order = _int_value(metadata.get("display_order"))
    boost += max(0.0, 0.025 - (0.005 * min(priority, 5)))
    boost += max(0.0, 0.015 - (0.003 * min(display_order, 5)))
    return boost


def _score_components(
    question: str,
    chunk_text: str,
    vector_score: float,
    source_type: str = "",
    metadata: dict[str, Any] | None = None,
) -> tuple[float, float]:
    expanded_terms = meaningful_tokens(question)
    overlap = len(expanded_terms & meaningful_tokens(chunk_text)) / max(1, len(expanded_terms))
    relevance = (
        (0.62 * overlap)
        + (0.22 * max(0.0, vector_score))
        + _source_type_boost(expanded_terms, source_type)
        + _ranking_signal_boost(expanded_terms, metadata or {})
    )
    relevance = min(1.0, max(0.0, relevance))
    return round(overlap, 6), relevance


def _score_row(question: str, row: dict[str, Any]) -> tuple[float, float, float]:
    vector_score = round(float(row["vector_score"] or 0.0), 6)
    lexical_overlap, final_relevance = _score_components(
        question,
        row["text"],
        vector_score,
        row["source_type"],
        row["chunk_metadata"] or {},
    )
    return vector_score, lexical_overlap, final_relevance


def _source_sort_id(row: dict[str, Any]) -> str:
    metadata = row["chunk_metadata"] or {}
    return _clean(metadata.get("source_record_id")) or _clean(row["source_id"])


def _best_row_per_source(scored_rows: list[ScoredRow]) -> list[ScoredRow]:
    best_by_source: dict[str, ScoredRow] = {}
    for scored in scored_rows:
        source_id = _source_sort_id(scored.row)
        current = best_by_source.get(source_id)
        if current is None or (scored.final_relevance, scored.row["title"]) > (
            current.final_relevance,
            current.row["title"],
        ):
            best_by_source[source_id] = scored
    return list(best_by_source.values())


def _chronology_key(scored: ScoredRow) -> tuple[int, int, int, str]:
    row = scored.row
    metadata = row["chunk_metadata"] or {}
    source_type_rank = CHRONOLOGY_SOURCE_ORDER.get(row["source_type"], 99)
    start_year = _int_value(metadata.get("start_year"), 9999)
    start_month = _int_value(metadata.get("start_month"), 12)
    return source_type_rank, start_year, start_month, row["title"]


def _work_history_chronology_key(scored: ScoredRow) -> tuple[int, int, int, str]:
    row = scored.row
    metadata = row["chunk_metadata"] or {}
    source_type_rank = 0 if row["source_type"] == "experience" else 1
    start_year = _int_value(metadata.get("start_year"), 9999)
    start_month = _int_value(metadata.get("start_month"), 12)
    return source_type_rank, start_year, start_month, row["title"]


def _broad_summary_key(scored: ScoredRow) -> tuple[int, int, int, int, str]:
    row = scored.row
    metadata = row["chunk_metadata"] or {}
    featured_rank = 0 if metadata.get("featured") else 1
    priority = _int_value(metadata.get("answer_priority"))
    display_order = _int_value(metadata.get("display_order"))
    source_type_rank = BROAD_SOURCE_ORDER.get(row["source_type"], 99)
    return featured_rank, priority, display_order, source_type_rank, row["title"]


def _rank_scored_rows(question: str, scored_rows: list[ScoredRow]) -> list[ScoredRow]:
    ranked = sorted(
        scored_rows,
        key=lambda scored: (scored.final_relevance, scored.row["title"]),
        reverse=True,
    )
    intent = _query_intent(question)
    if intent == QueryIntent.CHRONOLOGY:
        timeline_rows = [
            scored
            for scored in _best_row_per_source(ranked)
            if scored.row["source_type"] in CHRONOLOGY_SOURCE_ORDER
        ]
        timeline_rows.sort(
            key=_work_history_chronology_key
            if query_terms(question) & {"before", "role", "work", "job"}
            else _chronology_key
        )
        used_sources = {_source_sort_id(scored.row) for scored in timeline_rows}
        return timeline_rows + [
            scored for scored in ranked if _source_sort_id(scored.row) not in used_sources
        ]
    if intent == QueryIntent.BROAD_SUMMARY:
        emphasized_rows = [
            scored
            for scored in _best_row_per_source(ranked)
        ]
        emphasized_rows.sort(key=_broad_summary_key)
        used_sources = {_source_sort_id(scored.row) for scored in emphasized_rows}
        return emphasized_rows + [
            scored for scored in ranked if _source_sort_id(scored.row) not in used_sources
        ]
    return ranked


def _score_rows(question: str, rows: list[dict[str, Any]]) -> list[ScoredRow]:
    scored = []
    for row in rows:
        vector_score, lexical_overlap, final_relevance = _score_row(question, row)
        scored.append(ScoredRow(
            row=row,
            vector_score=vector_score,
            lexical_overlap=lexical_overlap,
            final_relevance=final_relevance,
        ))
    return scored


class PostgresPgvectorKnowledgeBackend:
    """SQLAlchemy adapter with pgvector ranking and a SQLite test fallback."""

    name = "postgres_pgvector"

    def __init__(self, embedding_provider: EmbeddingProvider | None = None) -> None:
        self.embedding_provider = embedding_provider or configured_embedding_provider()

    @property
    def version(self) -> str:
        return f"profile-{self.embedding_provider.name}-{self.embedding_provider.dimension}-v5"

    @property
    def requested_embedding_provider(self) -> str:
        return settings.embedding_provider

    @property
    def actual_embedding_provider(self) -> str:
        return self.embedding_provider.name

    @property
    def embedding_fallback_used(self) -> bool:
        return (
            self.requested_embedding_provider != self.actual_embedding_provider
            or bool(getattr(self.embedding_provider, "fallback_used", False))
        )

    @property
    def last_embedding_error(self) -> str | None:
        return getattr(self.embedding_provider, "last_error", None)

    async def _state(self, db: AsyncSession, owner_id: str) -> ProfileIndexState | None:
        result = await db.execute(select(ProfileIndexState).where(ProfileIndexState.owner_id == owner_id))
        return result.scalar_one_or_none()

    async def status(self, db: AsyncSession, owner_id: str) -> ProfileIndexStatusResponse:
        active = await get_active_snapshot(db, owner_id)
        candidate = await get_candidate_snapshot(db, owner_id)
        state = await self._state(db, owner_id)
        return ProfileIndexStatusResponse(
            owner_id=owner_id,
            published_version=active.version if active else None,
            candidate_version=candidate.version if candidate else None,
            indexed_version=state.indexed_snapshot_version if state else None,
            indexed_backend_version=state.backend_version if state else None,
            indexed_at=state.indexed_at.isoformat() if state else None,
            chunk_count=state.chunk_count if state else 0,
            is_stale=bool(
                active and (
                    state is None
                    or state.indexed_snapshot_version != active.version
                    or state.backend_version != self.version
                )
            ),
            requested_embedding_provider=(
                state.requested_embedding_provider if state else self.requested_embedding_provider
            ),
            actual_embedding_provider=(
                state.actual_embedding_provider if state else self.actual_embedding_provider
            ),
            embedding_model=state.embedding_model if state else settings.embedding_model,
            embedding_fallback_used=(
                state.embedding_fallback_used if state else self.embedding_fallback_used
            ),
            last_embedding_error=(
                state.last_embedding_error if state else self.last_embedding_error
            ),
        )

    async def index_snapshot(
        self, db: AsyncSession, snapshot: PublishedProfileSnapshot
    ) -> list[ProfileIndexChunk]:
        owner_id = snapshot.owner_id
        state = await self._state(db, owner_id)
        if (
            state
            and state.indexed_snapshot_version == snapshot.version
            and state.backend_version == self.version
        ):
            result = await db.execute(
                select(ProfileIndexChunk)
                .where(
                    ProfileIndexChunk.owner_id == owner_id,
                    ProfileIndexChunk.snapshot_version == snapshot.version,
                )
                .order_by(ProfileIndexChunk.source_type, ProfileIndexChunk.title)
            )
            chunks = list(result.scalars().all())
            if chunks:
                return chunks

        await db.execute(delete(ProfileIndexChunk).where(ProfileIndexChunk.owner_id == owner_id))
        stored_chunks: list[ProfileIndexChunk] = []
        for chunk in build_profile_chunks(snapshot.snapshot):
            embedding = await self.embedding_provider.embed(chunk.text)
            stored = ProfileIndexChunk(
                id=f"profile_chunk_{uuid.uuid4().hex}", owner_id=owner_id,
                snapshot_version=snapshot.version, source_type=chunk.source_type,
                source_id=chunk.source_id, title=chunk.title, quote=chunk.quote,
                text=chunk.text, chunk_metadata=chunk.metadata, embedding=embedding,
            )
            db.add(stored)
            stored_chunks.append(stored)

        now = datetime.now(timezone.utc)
        if state is None:
            db.add(ProfileIndexState(
                owner_id=owner_id, indexed_snapshot_version=snapshot.version,
                backend_version=self.version, chunk_count=len(stored_chunks), indexed_at=now,
                requested_embedding_provider=self.requested_embedding_provider,
                actual_embedding_provider=self.actual_embedding_provider,
                embedding_model=settings.embedding_model,
                embedding_fallback_used=self.embedding_fallback_used,
                last_embedding_error=self.last_embedding_error,
            ))
        else:
            state.indexed_snapshot_version = snapshot.version
            state.backend_version = self.version
            state.requested_embedding_provider = self.requested_embedding_provider
            state.actual_embedding_provider = self.actual_embedding_provider
            state.embedding_model = settings.embedding_model
            state.embedding_fallback_used = self.embedding_fallback_used
            state.last_embedding_error = self.last_embedding_error
            state.chunk_count = len(stored_chunks)
            state.indexed_at = now

        await db.flush()
        if db.bind and db.bind.dialect.name == "postgresql":
            for chunk in stored_chunks:
                await db.execute(
                    text(
                        "UPDATE profile_index_chunks "
                        "SET embedding_vector = CAST(:embedding AS vector) WHERE id = :chunk_id"
                    ),
                    {"embedding": _vector_literal(chunk.embedding), "chunk_id": chunk.id},
                )
        await db.flush()
        return stored_chunks

    async def retrieve(
        self, db: AsyncSession, owner_id: str, question: str, *, limit: int = 3
    ) -> RetrievalResult:
        state = await self._state(db, owner_id)
        if state is None:
            raise ValueError("Index the published profile before asking questions.")

        snapshot_result = await db.execute(
            select(PublishedProfileSnapshot).where(
                PublishedProfileSnapshot.owner_id == owner_id,
                PublishedProfileSnapshot.version == state.indexed_snapshot_version,
            )
        )
        indexed_snapshot = snapshot_result.scalar_one_or_none()
        if indexed_snapshot is None:
            raise ValueError("The indexed published profile snapshot is unavailable.")

        query_embedding = await self.embedding_provider.embed(question)
        if db.bind and db.bind.dialect.name == "postgresql":
            rows = await self._postgres_rows(
                db, owner_id, state.indexed_snapshot_version, query_embedding, max(limit * 4, limit)
            )
        else:
            rows = await self._sqlite_rows(db, owner_id, state.indexed_snapshot_version, query_embedding)

        candidates = []
        for scored_row in _rank_scored_rows(question, _score_rows(question, rows)):
            row = scored_row.row
            candidates.append(
                EvidenceCandidate(
                    chunk_id=row["id"], source_type=row["source_type"], source_id=row["source_id"],
                    title=row["title"], quote=row["quote"], text=row["text"],
                    metadata=row["chunk_metadata"] or {},
                    relevance=scored_row.final_relevance,
                )
            )
        return RetrievalResult(
            owner_name=_clean(indexed_snapshot.snapshot.get("owner_name")),
            snapshot_version=state.indexed_snapshot_version,
            candidates=candidates[:limit],
        )

    async def retrieve_debug(
        self, db: AsyncSession, owner_id: str, question: str, *, limit: int = 3
    ) -> RetrievalDebugResult:
        state = await self._state(db, owner_id)
        if state is None:
            raise ValueError("Index the published profile before debugging retrieval.")

        snapshot_result = await db.execute(
            select(PublishedProfileSnapshot).where(
                PublishedProfileSnapshot.owner_id == owner_id,
                PublishedProfileSnapshot.version == state.indexed_snapshot_version,
            )
        )
        indexed_snapshot = snapshot_result.scalar_one_or_none()
        if indexed_snapshot is None:
            raise ValueError("The indexed published profile snapshot is unavailable.")

        query_embedding = await self.embedding_provider.embed(question)
        if db.bind and db.bind.dialect.name == "postgresql":
            rows = await self._postgres_rows(
                db, owner_id, state.indexed_snapshot_version, query_embedding, max(limit * 4, limit)
            )
        else:
            rows = await self._sqlite_rows(db, owner_id, state.indexed_snapshot_version, query_embedding)

        ranked = _rank_scored_rows(question, _score_rows(question, rows))

        candidates = [
            RetrievalDebugCandidate(
                rank=index,
                chunk_id=scored_row.row["id"],
                source_type=scored_row.row["source_type"],
                source_id=scored_row.row["source_id"],
                title=scored_row.row["title"],
                quote=scored_row.row["quote"],
                text=scored_row.row["text"],
                metadata=scored_row.row["chunk_metadata"] or {},
                vector_score=scored_row.vector_score,
                lexical_overlap=scored_row.lexical_overlap,
                final_relevance=scored_row.final_relevance,
                selected=index <= limit and scored_row.final_relevance >= settings.profile_partial_threshold,
            )
            for index, scored_row in enumerate(ranked, start=1)
        ]
        return RetrievalDebugResult(
            owner_name=_clean(indexed_snapshot.snapshot.get("owner_name")),
            snapshot_version=state.indexed_snapshot_version,
            query_terms=sorted(query_terms(question)),
            expanded_terms=sorted(meaningful_tokens(question)),
            candidates=candidates,
        )

    async def _postgres_rows(
        self, db: AsyncSession, owner_id: str, snapshot_version: int,
        query_embedding: list[float], limit: int,
    ) -> list[dict[str, Any]]:
        result = await db.execute(
            text(
                "SELECT id, source_type, source_id, title, quote, text, chunk_metadata, "
                "GREATEST(0, 1 - (embedding_vector <=> CAST(:embedding AS vector))) AS vector_score "
                "FROM profile_index_chunks "
                "WHERE owner_id = :owner_id AND snapshot_version = :snapshot_version "
                "AND embedding_vector IS NOT NULL "
                "ORDER BY embedding_vector <=> CAST(:embedding AS vector) LIMIT :limit"
            ),
            {
                "embedding": _vector_literal(query_embedding), "owner_id": owner_id,
                "snapshot_version": snapshot_version, "limit": limit,
            },
        )
        return [dict(row) for row in result.mappings().all()]

    async def _sqlite_rows(
        self, db: AsyncSession, owner_id: str, snapshot_version: int,
        query_embedding: list[float],
    ) -> list[dict[str, Any]]:
        result = await db.execute(
            select(ProfileIndexChunk).where(
                ProfileIndexChunk.owner_id == owner_id,
                ProfileIndexChunk.snapshot_version == snapshot_version,
            )
        )
        return [
            {
                "id": chunk.id, "source_type": chunk.source_type, "source_id": chunk.source_id,
                "title": chunk.title, "quote": chunk.quote, "text": chunk.text,
                "chunk_metadata": chunk.chunk_metadata,
                "vector_score": cosine_similarity(query_embedding, chunk.embedding),
            }
            for chunk in result.scalars().all()
        ]


DEFAULT_KNOWLEDGE_BACKEND = PostgresPgvectorKnowledgeBackend()


def _stable_assignment(session_id: str) -> str:
    digest = hashlib.sha256(f"{settings.retrieval_ab_salt}:{session_id}".encode("utf-8")).digest()
    return "postgres_pgvector" if digest[0] < 128 else "cognee"


def _cognee_dataset_name(owner_id: str, snapshot_version: int) -> str:
    safe_owner = re.sub(r"[^a-zA-Z0-9_]+", "_", owner_id).strip("_") or "owner"
    return f"{settings.cognee_dataset_prefix}_{safe_owner}_v{snapshot_version}"


_COGNEE_INDEXED_DATASETS: dict[str, dict[str, Any]] = {}


def _cognee_document_text(chunk: ProfileChunk) -> str:
    metadata = {
        "source_type": chunk.source_type,
        "source_id": chunk.source_id,
        "title": chunk.title,
        "quote": chunk.quote,
        "metadata": chunk.metadata,
    }
    return f"TAARS_SOURCE {metadata}\n{chunk.text}"


class CogneeWorkerClient:
    """HTTP client for the isolated local Cognee worker."""

    async def index(self, dataset: str, documents: list[str], node_set: list[str]) -> None:
        async with httpx.AsyncClient(
            base_url=settings.cognee_service_url,
            timeout=settings.cognee_request_timeout_seconds,
        ) as client:
            response = await client.post(
                "/index",
                json={
                    "dataset": dataset,
                    "documents": documents,
                    "node_set": node_set,
                },
            )
            response.raise_for_status()

    async def search(self, dataset: str, question: str, *, top_k: int) -> Any:
        async with httpx.AsyncClient(
            base_url=settings.cognee_service_url,
            timeout=settings.cognee_request_timeout_seconds,
        ) as client:
            response = await client.post(
                "/search",
                json={
                    "dataset": dataset,
                    "question": question,
                    "top_k": top_k,
                },
            )
            response.raise_for_status()
        return response.json().get("results", [])


def _context_items(results: Any) -> list[tuple[str, Any]]:
    if isinstance(results, str):
        return [(results, results)]
    if isinstance(results, dict):
        value = results.get("search_result") or results.get("text") or results.get("context")
        return [(str(value), results)] if value else []
    if isinstance(results, list):
        items: list[tuple[str, Any]] = []
        for item in results:
            items.extend(_context_items(item))
        return items
    text_value = getattr(results, "text", None) or getattr(results, "search_result", None)
    return [(str(text_value), results)] if text_value else []


def _candidate_from_context(
    question: str,
    context: str,
    raw_result: Any,
    chunks: list[ProfileChunk],
    index: int,
) -> EvidenceCandidate | None:
    context_terms = meaningful_tokens(context)
    if not context_terms:
        return None
    best_chunk: ProfileChunk | None = None
    best_overlap = -1.0
    for chunk in chunks:
        overlap = len(context_terms & meaningful_tokens(chunk.text)) / max(1, len(context_terms))
        if overlap > best_overlap:
            best_chunk = chunk
            best_overlap = overlap
    if best_chunk is None:
        return None
    _, relevance = _score_components(question, best_chunk.text, 0.0, best_chunk.source_type, best_chunk.metadata)
    return EvidenceCandidate(
        chunk_id=f"cognee_context_{index}_{best_chunk.source_id}_{best_chunk.metadata.get('passage_index', 0)}",
        source_type=best_chunk.source_type,
        source_id=best_chunk.source_id,
        title=best_chunk.title,
        quote=best_chunk.quote,
        text=best_chunk.text,
        metadata={
            **best_chunk.metadata,
            "cognee_context": context[:2000],
            "cognee_context_index": index,
            "cognee_raw_type": type(raw_result).__name__,
            "cognee_raw_id": (
                str(raw_result.get("id"))
                if isinstance(raw_result, dict) and raw_result.get("id") is not None
                else str(getattr(raw_result, "id", ""))
            ),
        },
        relevance=relevance,
    )


class CogneeKnowledgeBackend:
    """HTTP adapter for an isolated local Cognee worker."""

    name = "cognee"
    version = "cognee-chunks-v1"

    def __init__(self, worker_client: CogneeWorkerClient | None = None) -> None:
        self.worker_client = worker_client or CogneeWorkerClient()

    async def status(self, db: AsyncSession, owner_id: str) -> ProfileIndexStatusResponse:
        active = await get_active_snapshot(db, owner_id)
        candidate = await get_candidate_snapshot(db, owner_id)
        indexed = _COGNEE_INDEXED_DATASETS.get(owner_id)
        indexed_version = indexed["snapshot_version"] if indexed else None
        return ProfileIndexStatusResponse(
            owner_id=owner_id,
            published_version=active.version if active else None,
            candidate_version=candidate.version if candidate else None,
            indexed_version=indexed_version,
            indexed_backend_version=self.version if indexed else None,
            indexed_at=indexed["indexed_at"] if indexed else None,
            chunk_count=indexed["chunk_count"] if indexed else 0,
            is_stale=bool(
                active and (
                    indexed is None
                    or indexed_version != active.version
                    or indexed["backend_version"] != self.version
                )
            ),
            requested_embedding_provider="cognee",
            actual_embedding_provider="cognee",
            embedding_model=None,
            embedding_fallback_used=False,
            last_embedding_error=None,
        )

    async def index_snapshot(
        self, db: AsyncSession, snapshot: PublishedProfileSnapshot
    ) -> list[ProfileIndexChunk]:
        chunks = build_profile_chunks(snapshot.snapshot)
        dataset = _cognee_dataset_name(snapshot.owner_id, snapshot.version)
        documents = [_cognee_document_text(chunk) for chunk in chunks]
        if documents:
            await self.worker_client.index(
                dataset,
                documents,
                [snapshot.owner_id, f"profile_v{snapshot.version}"],
            )
        _COGNEE_INDEXED_DATASETS[snapshot.owner_id] = {
            "snapshot_version": snapshot.version,
            "backend_version": self.version,
            "dataset": dataset,
            "chunk_count": len(chunks),
            "indexed_at": datetime.now(timezone.utc).isoformat(),
        }
        return []

    async def retrieve(
        self, db: AsyncSession, owner_id: str, question: str, *, limit: int = 3
    ) -> RetrievalResult:
        debug = await self.retrieve_debug(db, owner_id, question, limit=limit)
        return RetrievalResult(
            owner_name=debug.owner_name,
            snapshot_version=debug.snapshot_version,
            candidates=[
                EvidenceCandidate(
                    chunk_id=item.chunk_id,
                    source_type=item.source_type,
                    source_id=item.source_id,
                    title=item.title,
                    quote=item.quote,
                    text=item.text,
                    metadata=item.metadata,
                    relevance=item.final_relevance,
                )
                for item in debug.candidates[:limit]
            ],
        )

    async def retrieve_debug(
        self, db: AsyncSession, owner_id: str, question: str, *, limit: int = 3
    ) -> RetrievalDebugResult:
        snapshot = await get_active_snapshot(db, owner_id)
        if snapshot is None:
            raise ValueError("Publish and index a profile before using Cognee retrieval.")

        chunks = build_profile_chunks(snapshot.snapshot)
        dataset = _cognee_dataset_name(owner_id, snapshot.version)
        indexed = _COGNEE_INDEXED_DATASETS.get(owner_id)
        if indexed is None or indexed["snapshot_version"] != snapshot.version:
            raise ValueError("Index the published profile with Cognee before using Cognee retrieval.")
        results = await self.worker_client.search(dataset, question, top_k=max(limit * 4, limit))
        candidates = [
            candidate
            for index, (context, raw_result) in enumerate(_context_items(results), start=1)
            if (candidate := _candidate_from_context(question, context, raw_result, chunks, index)) is not None
        ]
        ranked = sorted(candidates, key=lambda candidate: (candidate.relevance, candidate.title), reverse=True)
        return RetrievalDebugResult(
            owner_name=_clean(snapshot.snapshot.get("owner_name")),
            snapshot_version=snapshot.version,
            query_terms=sorted(query_terms(question)),
            expanded_terms=sorted(meaningful_tokens(question)),
            candidates=[
                RetrievalDebugCandidate(
                    rank=index,
                    chunk_id=candidate.chunk_id,
                    source_type=candidate.source_type,
                    source_id=candidate.source_id,
                    title=candidate.title,
                    quote=candidate.quote,
                    text=candidate.text,
                    metadata=candidate.metadata,
                    vector_score=0.0,
                    lexical_overlap=0.0,
                    final_relevance=candidate.relevance,
                    selected=index <= limit and candidate.relevance >= settings.profile_partial_threshold,
                )
                for index, candidate in enumerate(ranked, start=1)
            ],
        )


COGNEE_KNOWLEDGE_BACKEND = CogneeKnowledgeBackend()


def knowledge_backend_by_name(name: str) -> KnowledgeBackend:
    if name == DEFAULT_KNOWLEDGE_BACKEND.name:
        return DEFAULT_KNOWLEDGE_BACKEND
    if name == COGNEE_KNOWLEDGE_BACKEND.name:
        return COGNEE_KNOWLEDGE_BACKEND
    raise ValueError(f"Unknown retrieval backend: {name}")


def configured_knowledge_backend() -> KnowledgeBackend:
    if settings.retrieval_backend == "cognee":
        return COGNEE_KNOWLEDGE_BACKEND
    return DEFAULT_KNOWLEDGE_BACKEND


def assigned_knowledge_backend(session_id: str | None = None) -> KnowledgeBackend:
    if settings.retrieval_backend == "ab" and session_id:
        return knowledge_backend_by_name(_stable_assignment(session_id))
    return configured_knowledge_backend()


def comparison_knowledge_backends() -> list[KnowledgeBackend]:
    if settings.retrieval_backend in {"cognee", "ab"}:
        return [DEFAULT_KNOWLEDGE_BACKEND, COGNEE_KNOWLEDGE_BACKEND]
    return [DEFAULT_KNOWLEDGE_BACKEND]
