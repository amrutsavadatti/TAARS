"""Published-profile indexing and retrieval adapter contract."""

from __future__ import annotations

import hashlib
import math
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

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
    }
    if extra:
        metadata.update(extra)
    return metadata


def build_profile_chunks(snapshot: dict[str, Any]) -> list[ProfileChunk]:
    chunks: list[ProfileChunk] = []
    for item in snapshot.get("experiences", []):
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
        if item.get("visibility", "public") != "public":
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
        chunks.extend(_chunks(
            "skill", item.get("id"), _clean(item.get("name")),
            _join([
                _clean(item.get("category")), " ".join(item.get("aliases", [])),
                _clean(item.get("context")), _clean(item.get("evidence")),
            ]),
            _record_metadata(item, {"category": item.get("category")}),
        ))

    for item in snapshot.get("education", []):
        title = _join([
            _clean(item.get("credential")), _clean(item.get("field")),
            f"at {_clean(item.get('institution'))}" if item.get("institution") else "",
        ])
        chunks.extend(_chunks(
            "education", item.get("id"), title,
            _join([_clean(item.get("summary")), _clean(item.get("outcome"))]),
            _record_metadata(item, {"date_range": _date_range(item)}), _date_range(item),
        ))

    for item in snapshot.get("certifications", []):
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


class PostgresPgvectorKnowledgeBackend:
    """SQLAlchemy adapter with pgvector ranking and a SQLite test fallback."""

    name = "postgres_pgvector"

    def __init__(self, embedding_provider: EmbeddingProvider | None = None) -> None:
        self.embedding_provider = embedding_provider or configured_embedding_provider()

    @property
    def version(self) -> str:
        return f"profile-{self.embedding_provider.name}-{self.embedding_provider.dimension}-v4"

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
        for row in rows:
            _, _, relevance = _score_row(question, row)
            candidates.append(
                EvidenceCandidate(
                    chunk_id=row["id"], source_type=row["source_type"], source_id=row["source_id"],
                    title=row["title"], quote=row["quote"], text=row["text"],
                    metadata=row["chunk_metadata"] or {},
                    relevance=relevance,
                )
            )
        candidates.sort(key=lambda candidate: (candidate.relevance, candidate.title), reverse=True)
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

        scored = []
        for row in rows:
            vector_score, lexical_overlap, final_relevance = _score_row(question, row)
            scored.append({
                **row,
                "vector_score": vector_score,
                "lexical_overlap": lexical_overlap,
                "final_relevance": final_relevance,
            })
        scored.sort(key=lambda row: (row["final_relevance"], row["title"]), reverse=True)

        candidates = [
            RetrievalDebugCandidate(
                rank=index,
                chunk_id=row["id"],
                source_type=row["source_type"],
                source_id=row["source_id"],
                title=row["title"],
                quote=row["quote"],
                text=row["text"],
                metadata=row["chunk_metadata"] or {},
                vector_score=row["vector_score"],
                lexical_overlap=row["lexical_overlap"],
                final_relevance=row["final_relevance"],
                selected=index <= limit and row["final_relevance"] >= settings.profile_partial_threshold,
            )
            for index, row in enumerate(scored, start=1)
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
