"""Complete lists of roles, projects, skills and so on, from the owner's live facts.

Search returns the closest few passages. "List all their projects" needs them all.
"""

import uuid
from dataclasses import dataclass, replace

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.retrieval.skills import same_skill
from app.storage.db import owner_session
from app.storage.live import live_facts
from app.storage.models import Fact
from app.text import mentions, plain


@dataclass(frozen=True)
class FactInfo:
    id: uuid.UUID  # what an answer cites
    kind: str
    title: str
    organization: str | None
    start_date: str | None
    end_date: str | None
    is_current: bool
    skills: tuple[str, ...]
    summary: str | None


def _info(fact: Fact) -> FactInfo:
    return FactInfo(
        fact.id, fact.kind, fact.title, fact.organization, fact.start_date, fact.end_date,
        fact.is_current, tuple(fact.skills), fact.summary,
    )


def full_title(title: str, organization: str | None) -> str:
    """How a fact is named to models and visitors: "Engineer at Northwind"."""
    return f"{title} at {organization}" if organization else title


def has_skill(fact: FactInfo, skill: str) -> bool:
    named = (*fact.skills, fact.title) if fact.kind == "skill" else fact.skills
    return any(same_skill(skill, name) for name in named)


def _detail(fact: FactInfo) -> int:
    """How much a copy of a fact says, to keep the fullest one."""
    dates = (fact.start_date or "") + (fact.end_date or "")
    return len(dates) * 100 + len(fact.skills) * 10 + bool(fact.summary)


def _without_repeats(facts: list[FactInfo]) -> list[FactInfo]:
    """One of each, when two documents state the same thing.

    The fullest copy is kept, with the skills named in any of them.
    """
    unique: dict[tuple, FactInfo] = {}
    for fact in facts:
        year = (fact.start_date or "")[:4]
        key = (fact.kind, plain(fact.title), plain(fact.organization or ""), year)
        if other := unique.get(key):
            skills = tuple(dict.fromkeys((*other.skills, *fact.skills)))
            fact = replace(max(other, fact, key=_detail), skills=skills)
        unique[key] = fact
    return list(unique.values())


def _newest_first(fact: FactInfo) -> tuple:
    end = "9999" if fact.is_current else fact.end_date or ""
    return end, fact.start_date or "", plain(fact.title)


async def lookup_facts(
    sessions: async_sessionmaker[AsyncSession],
    owner_id: uuid.UUID,
    *,
    kind: str | None = None,
    skill: str | None = None,
    organization: str | None = None,
) -> list[FactInfo]:
    """Every matching fact, newest first. owner_id must come from the API key."""
    query = live_facts(owner_id).order_by(Fact.document_id, Fact.source_block, Fact.id)
    if kind:
        query = query.where(Fact.kind == kind)
    async with owner_session(sessions, owner_id) as session:
        facts = [_info(fact) for fact in await session.scalars(query)]
    # One owner has few facts, so the rest of the filtering is done here.
    if skill:
        facts = [f for f in facts if has_skill(f, skill)]
    if organization:
        facts = [f for f in facts if mentions(f.organization or "", organization)]
    return sorted(_without_repeats(facts), key=_newest_first, reverse=True)
