"""What flows through the answer graph.

The owner ID is not in the state. The server passes it as runtime context, so
no step, and no model reply, can change whose data is read.
"""

import operator
import uuid
from dataclasses import dataclass
from typing import Annotated, Literal, TypedDict

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.embeddings import Embedder
from app.llm import LLMClient
from app.retrieval.profile import ProfileItem
from app.storage.conversations import Status, Turn
from app.storage.owner_settings import OwnerSettings

Scope = Literal[
    "career", "job_fit", "vibe", "logistics", "protected", "unrelated", "manipulation",
    "greeting", "thanks",
]
# Logistics is answered too, but only if the owner has opted in.
IN_SCOPE: tuple[Scope, ...] = ("career", "job_fit", "vibe")
# Talking to the assistant, not asking about the owner. Code replies to these.
SMALL_TALK: tuple[Scope, ...] = ("greeting", "thanks")
QuestionType = Literal["fact", "list", "duration", "links", "opinion"]

# How well the evidence covers a part. "failed" means it couldn't be checked.
Verdict = Literal["enough", "partial", "none", "failed"]


@dataclass(frozen=True)
class ChatContext:
    """Set by the server for each request, and read-only inside the graph."""

    owner_id: uuid.UUID  # from the API key, never from the visitor or a model
    sessions: async_sessionmaker[AsyncSession]
    llm: LLMClient
    embedder: Embedder
    preview: bool = False  # the owner trying it: nothing is logged as a gap


@dataclass(frozen=True)
class QuestionPart:
    text: str
    scope: Scope = "career"
    type: QuestionType = "fact"  # a hint for research
    connect: bool = False  # they want to meet or get in touch


def is_researched(part: QuestionPart, *, answer_logistics: bool) -> bool:
    """The scope policy: whether this part is looked into, or declined."""
    return part.scope in IN_SCOPE or (part.scope == "logistics" and answer_logistics)


def is_small_talk(parts: list[QuestionPart]) -> bool:
    """Whether nothing was asked about the owner at all."""
    return bool(parts) and all(part.scope in SMALL_TALK for part in parts)


@dataclass(frozen=True)
class Evidence:
    id: uuid.UUID  # of a chunk, fact, link or profile field
    text: str
    # If set, code writes this into the answer and the writing model isn't shown it.
    line: str | None = None


@dataclass(frozen=True)
class Finding:
    """What research concluded about one part."""

    verdict: Verdict
    evidence: tuple[Evidence, ...] = ()
    notes: tuple[str, ...] = ()  # what code worked out, such as a length of time


@dataclass(frozen=True)
class PartResult:
    index: int  # the part's position, since branches can finish in any order
    finding: Finding


@dataclass(frozen=True)
class Source:
    """Something the answer cites."""

    label: str  # as written in the answer, such as "S1"
    id: uuid.UUID
    type: str  # "chunk", "fact", "link", "profile" or "answer"
    title: str
    url: str | None


class ChatInput(TypedDict):
    session_id: str
    question: str


class ChatOutput(TypedDict):
    answer: str
    sources: list[Source]
    status: Status
    unanswered: list[str]  # the parts not fully answered
    offer_booking: bool  # they asked to meet, and there is a link to offer
    labelled: bool  # whether to show how well the answer is grounded


class ChatState(ChatInput, ChatOutput):
    history: list[Turn]
    settings: OwnerSettings
    profile: list[ProfileItem]  # shared fields only
    parts: list[QuestionPart]
    dropped: int  # parts beyond the limit, which were not looked at
    results: Annotated[list[PartResult], operator.add]  # merged from the branches


class ResearchInput(TypedDict):
    """What one research branch is given."""

    index: int
    part: QuestionPart
    profile: list[ProfileItem]
    can_book: bool
