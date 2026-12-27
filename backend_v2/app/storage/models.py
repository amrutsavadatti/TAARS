"""Database tables. Every change here needs a matching migration."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    MetaData,
    String,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
    true,
)
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


# The size of a text-embedding-3-small vector.
EMBEDDING_DIMENSIONS = 1536


class Base(DeclarativeBase):
    # Predictable constraint names, so later migrations can refer to them.
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
        }
    )


class Owner(Base):
    __tablename__ = "owners"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    name: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Both empty until a login is set. The email is stored in lower case.
    email: Mapped[str | None] = mapped_column(unique=True)
    password_hash: Mapped[str | None]


class LoginSession(Base):
    __tablename__ = "login_sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("owners.id", ondelete="CASCADE"), index=True
    )
    # Only the hash is stored, as for API keys.
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProfileAnswer(Base):
    """One filled-in field of the owner's questionnaire."""

    __tablename__ = "profile_answers"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("owners.id", ondelete="CASCADE"), primary_key=True
    )
    field: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[str]
    # Visitors are told nothing about a field until the owner switches this on.
    shared: Mapped[bool] = mapped_column(server_default=false())


class OwnerAnswer(Base):
    """A question and the answer the owner wrote for it."""

    __tablename__ = "owner_answers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("owners.id", ondelete="CASCADE"), index=True
    )
    question: Mapped[str]
    answer: Mapped[str]
    # Switched off, it is kept but never used.
    active: Mapped[bool] = mapped_column(server_default=true())
    embedding: Mapped[list[float]] = mapped_column(VECTOR(EMBEDDING_DIMENSIONS))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DistinctFacts(Base):
    """Two facts that look alike and the owner says aren't the same thing."""

    __tablename__ = "distinct_facts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["first_id", "owner_id"],
            ["facts.id", "facts.owner_id"],
            name="fk_distinct_facts_first",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["second_id", "owner_id"],
            ["facts.id", "facts.owner_id"],
            name="fk_distinct_facts_second",
            ondelete="CASCADE",
        ),
    )

    # The smaller ID is the first, so a pair is stored once.
    first_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    second_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(index=True)


class ApiKey(Base):
    __tablename__ = "api_keys"
    __table_args__ = (CheckConstraint("kind IN ('chat', 'owner')", name="kind"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("owners.id", ondelete="CASCADE"), index=True
    )
    # Only the hash is stored. The key itself is shown once, when it is created.
    key_hash: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("owner_id", "content_hash", name="uq_documents_owner_id_content_hash"),
        UniqueConstraint("id", "owner_id", name="uq_documents_id_owner_id"),
        # A document can have one new version waiting at a time.
        UniqueConstraint("replaces_id", name="uq_documents_replaces_id"),
        ForeignKeyConstraint(
            ["replaces_id", "owner_id"],
            ["documents.id", "documents.owner_id"],
            name="fk_documents_replaces",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "document_type IN ('resume', 'project', 'article', 'notes', 'other')",
            name="document_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("owners.id", ondelete="CASCADE"), index=True
    )
    filename: Mapped[str]
    # SHA-256 of the file, to recognize a repeat upload by the same owner.
    content_hash: Mapped[str]
    size_bytes: Mapped[int]
    # A new version is its own row, pointing at the one it replaces until it is
    # approved. Then the old row is deleted and this is cleared.
    replaces_id: Mapped[uuid.UUID | None]
    version: Mapped[int] = mapped_column(server_default=text("1"))
    # Set by the pipeline. Empty until the document has been processed.
    document_type: Mapped[str | None]
    # When the owner approved it. Until then, nothing from it is shown to visitors.
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Private details taken out: each one's category and place, never its text.
    removed: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'"))


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        CheckConstraint("status IN ('queued', 'running', 'done', 'failed')", name="status"),
        ForeignKeyConstraint(
            ["document_id", "owner_id"],
            ["documents.id", "documents.owner_id"],
            name="fk_ingestion_jobs_document",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID]
    document_id: Mapped[uuid.UUID] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(server_default=text("'queued'"))
    attempts: Mapped[int] = mapped_column(server_default=text("0"))
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Why it failed, in words the owner can read.
    error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Fact(Base):
    """One thing a document says about the owner."""

    __tablename__ = "facts"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('role', 'project', 'skill', 'education', 'achievement')", name="kind"
        ),
        # Lets a link refer to a fact of the same owner only.
        UniqueConstraint("id", "owner_id", name="uq_facts_id_owner_id"),
        ForeignKeyConstraint(
            ["document_id", "owner_id"],
            ["documents.id", "documents.owner_id"],
            name="fk_facts_document",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID] = mapped_column(index=True)
    document_id: Mapped[uuid.UUID] = mapped_column(index=True)
    kind: Mapped[str]
    title: Mapped[str]
    organization: Mapped[str | None]
    # "2021" or "2021-08": only as precise as the document is.
    start_date: Mapped[str | None]
    end_date: Mapped[str | None]
    is_current: Mapped[bool]
    skills: Mapped[list[str]] = mapped_column(ARRAY(String))
    summary: Mapped[str | None]
    # Where it came from: the block's position in the parsed document, and its text.
    source_block: Mapped[int]
    source_text: Mapped[str]
    page: Mapped[int | None]
    excluded: Mapped[bool] = mapped_column(server_default=text("false"))
    # Set once the owner has looked at the text around a left-out fact.
    text_checked: Mapped[bool] = mapped_column(server_default=text("false"))
    # Set on a fact left out because it was combined into another one.
    combined_into: Mapped[uuid.UUID | None]
    # Set on the one kept: what it said before.
    before_combining: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


class Link(Base):
    """A URL found in a document. Code collects these, never the model."""

    __tablename__ = "links"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id", "owner_id"],
            ["documents.id", "documents.owner_id"],
            name="fk_links_document",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["fact_id", "owner_id"],
            ["facts.id", "facts.owner_id"],
            name="fk_links_fact",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID] = mapped_column(index=True)
    document_id: Mapped[uuid.UUID] = mapped_column(index=True)
    fact_id: Mapped[uuid.UUID | None] = mapped_column(index=True)  # what it belongs to
    combined_from: Mapped[uuid.UUID | None]  # the fact it moved from
    url: Mapped[str]
    text: Mapped[str]
    source_block: Mapped[int]
    page: Mapped[int | None]
    excluded: Mapped[bool] = mapped_column(server_default=false())


class StoredChunk(Base):
    """A piece of a document, ready for search."""

    __tablename__ = "chunks"
    __table_args__ = (
        # One chunk per position, so indexing twice can't leave duplicates.
        UniqueConstraint("document_id", "position", name="uq_chunks_document_id_position"),
        ForeignKeyConstraint(
            ["document_id", "owner_id"],
            ["documents.id", "documents.owner_id"],
            name="fk_chunks_document",
            ondelete="CASCADE",
        ),
        Index("ix_chunks_search", "search", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID] = mapped_column(index=True)
    document_id: Mapped[uuid.UUID]
    position: Mapped[int]  # order within the document
    context: Mapped[str]
    content: Mapped[str]
    page: Mapped[int | None]
    first_block: Mapped[int]
    last_block: Mapped[int]
    excluded: Mapped[bool] = mapped_column(server_default=text("false"))
    embedding: Mapped[list[float]] = mapped_column(VECTOR(EMBEDDING_DIMENSIONS))
    # The keyword index. Postgres fills it in from the two text columns.
    search: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('english'::regconfig, context || ' ' || content)", persisted=True),
    )


class Conversation(Base):
    """One visitor's chat with one owner's assistant."""

    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("owner_id", "session_id", name="uq_conversations_owner_id_session_id"),
        UniqueConstraint("id", "owner_id", name="uq_conversations_id_owner_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("owners.id", ondelete="CASCADE"))
    # Chosen by the visitor's browser, so it is only unique within an owner.
    session_id: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Message(Base):
    """One turn: what the visitor asked and what was answered."""

    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("status IN ('SUPPORTED', 'PARTIAL', 'UNANSWERABLE')", name="status"),
        ForeignKeyConstraint(
            ["conversation_id", "owner_id"],
            ["conversations.id", "conversations.owner_id"],
            name="fk_messages_conversation",
            ondelete="CASCADE",
        ),
        Index("ix_messages_conversation_id_number", "conversation_id", "number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID] = mapped_column(index=True)
    conversation_id: Mapped[uuid.UUID]
    # The order turns were saved in. Times can be equal; these can't.
    number: Mapped[int] = mapped_column(BigInteger, Identity())
    question: Mapped[str]
    answer: Mapped[str]
    status: Mapped[str]
    # IDs of the chunks, facts and links research found for the answer.
    evidence: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid))
    # The ones the answer cited. A visitor may open these.
    cited: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid), server_default=text("'{}'"))
    # The owner trying the chat. Unknown (null) on turns saved before this was kept.
    preview: Mapped[bool | None] = mapped_column(server_default=text("false"))
    # The visitor question this one means the same as, once grouped.
    topic: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OwnerSetting(Base):
    __tablename__ = "owner_settings"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("owners.id", ondelete="CASCADE"), primary_key=True
    )
    answer_logistics: Mapped[bool] = mapped_column(server_default=text("false"))
    booking_url: Mapped[str | None]
    widget_colors: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    avatar: Mapped[str | None]  # a PNG data URL
    # Their own model: provider, model and encrypted key. None uses the server's.
    llm: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


class ContentGap(Base):
    """A visitor's question that nothing approved could answer."""

    __tablename__ = "content_gaps"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("owners.id", ondelete="CASCADE"), index=True
    )
    question: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
