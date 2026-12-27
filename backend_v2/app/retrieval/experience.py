"""How long the owner has used a skill, held a kind of role or been with an employer.
Code does the sums.

Dates are often only years, so the answer is a range. Time that two entries
share is counted once. Paid roles and projects are kept apart, so that a long
side project doesn't read as years of work.
"""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.retrieval.facts import FactInfo, has_skill, lookup_facts
from app.text import mentions


@dataclass(frozen=True)
class Duration:
    at_least_months: int = 0
    at_most_months: int = 0


@dataclass(frozen=True)
class Experience:
    work: Duration
    projects: Duration
    counted: tuple[FactInfo, ...]  # the entries the durations come from
    undated: tuple[FactInfo, ...]  # they match, but their dates can't be used
    listed: bool  # the skill or role appears in the facts at all


def _months(value: str, *, earliest: bool) -> int:
    """A date as a count of months. A year alone could be any month in it."""
    year, _, month = value.partition("-")
    return int(year) * 12 + (int(month) if month else 1 if earliest else 12) - 1


def _span(fact: FactInfo, today: date) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """The shortest and longest stretch the dates allow, as (first, last) months."""
    now = today.year * 12 + today.month - 1
    end = None if fact.is_current else fact.end_date
    if not fact.start_date or (not fact.is_current and not end):
        return None
    first_possible = _months(fact.start_date, earliest=True)
    if first_possible > now:
        return None
    start_late = min(_months(fact.start_date, earliest=False), now)
    stop_early = now if end is None else min(_months(end, earliest=True), now)
    stop_late = now if end is None else min(_months(end, earliest=False), now)
    if stop_late < first_possible:  # ends before it starts
        return None
    # "2019 - 2019" is at least one month.
    shortest = (min(start_late, stop_early), stop_early)
    return shortest, (first_possible, stop_late)


def _total(spans: list[tuple[int, int]]) -> int:
    """Months covered by any of the spans, counting shared months once."""
    total, covered_to = 0, -1
    for first, last in sorted(spans):
        first = max(first, covered_to + 1)
        if last >= first:
            total += last - first + 1
            covered_to = last
    return total


def _duration(spans: list) -> Duration:
    return Duration(_total([s for s, _ in spans]), _total([s for _, s in spans]))


async def calculate_experience(
    sessions: async_sessionmaker[AsyncSession],
    owner_id: uuid.UUID,
    *,
    skill: str | None = None,
    role: str | None = None,
    organization: str | None = None,
    today: date | None = None,
) -> Experience:
    """Give a skill or a role, an employer, or one of each.

    owner_id must come from the API key.
    """
    if (skill and role) or not (skill or role or organization):
        raise ValueError("Give a skill or a role, not both, or an employer.")
    today = today or date.today()
    matches = await lookup_facts(
        sessions, owner_id, kind=None if skill else "role",
        skill=skill, organization=organization,
    )
    if role:
        matches = [f for f in matches if mentions(f.title, role)]

    spans: dict[str, list] = {"role": [], "project": []}
    counted, undated = [], []
    for fact in matches:
        if fact.kind not in spans:
            continue  # a degree or a skills list says nothing about duration
        if span := _span(fact, today):
            spans[fact.kind].append(span)
            counted.append(fact)
        else:
            undated.append(fact)
    return Experience(
        work=_duration(spans["role"]),
        projects=_duration(spans["project"]),
        counted=tuple(counted),
        undated=tuple(undated),
        listed=bool(matches),
    )
