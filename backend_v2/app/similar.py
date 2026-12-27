"""Which facts from different documents seem to be about the same thing.

Plain rules on kind, names and dates. They only suggest: the owner decides.
"""

import re
from collections.abc import Iterable
from typing import Protocol

# A repeated skill says nothing new.
KINDS = ("role", "project", "education", "achievement")
# Words that don't tell one title or employer from another.
STOPWORDS = {"a", "an", "and", "at", "in", "of", "the"}
GENERIC_ORGANIZATION = {"college", "company", "inc", "institute", "llc", "ltd", "university"}
# The share of the shorter title's words that the other one also has.
TITLE_MATCH = {"role": 0.6, "project": 0.6, "education": 0.5, "achievement": 0.6}


class Entry(Protocol):
    kind: str
    title: str
    organization: str | None
    start_date: str | None
    end_date: str | None
    is_current: bool


def _words(text: str | None, ignore: set[str] = frozenset()) -> set[str]:
    words = re.findall(r"[^\W_]+", (text or "").lower())
    # "Applications" and "application" are one word here.
    words = {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words}
    return words - STOPWORDS - ignore


def _title_overlap(a: Entry, b: Entry) -> float:
    first, second = _words(a.title), _words(b.title)
    if not first or not second:
        return 0.0
    shared = first & second
    # One shared word, such as "engineer", isn't enough between longer titles.
    if len(shared) < 2 and first != second:
        return 0.0
    return len(shared) / min(len(first), len(second))


def _not_after(earlier: str, later: str) -> bool:
    """Compared only as far as both are precise: "2025" and "2025-05" agree."""
    length = min(len(earlier), len(later))
    return earlier[:length] <= later[:length]


def _end(entry: Entry) -> str | None:
    return "9999" if entry.is_current else entry.end_date


def _dates_overlap(a: Entry, b: Entry) -> bool:
    """A missing date rules nothing out."""
    return all(
        start is None or end is None or _not_after(start, end)
        for start, end in ((a.start_date, _end(b)), (b.start_date, _end(a)))
    )


def _same_dates(a: Entry, b: Entry) -> bool:
    return all(
        x is not None and y is not None and _not_after(x, y) and _not_after(y, x)
        for x, y in ((a.start_date, b.start_date), (_end(a), _end(b)))
    )


def similar(a: Entry, b: Entry) -> bool:
    if a.kind != b.kind or a.kind not in KINDS or not _dates_overlap(a, b):
        return False
    ours = _words(a.organization, GENERIC_ORGANIZATION)
    theirs = _words(b.organization, GENERIC_ORGANIZATION)
    overlap = _title_overlap(a, b)
    if a.kind == "education":
        return bool(ours & theirs) or overlap >= TITLE_MATCH[a.kind]
    if overlap < TITLE_MATCH[a.kind]:
        return False
    # Two named employers with nothing in common are one job only if the dates
    # are the same: documents do name the same employer differently.
    if a.kind == "role" and ours and theirs and not ours & theirs:
        return _same_dates(a, b)
    return True


def group(items: list, pairs: Iterable[tuple[int, int]]) -> list[list]:
    """Items joined by any chain of pairs, in their first order."""
    root = list(range(len(items)))

    def find(i: int) -> int:
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i

    for i, j in pairs:
        root[find(i)] = find(j)
    groups: dict[int, list] = {}
    for i, item in enumerate(items):
        groups.setdefault(find(i), []).append(item)
    return [found for found in groups.values() if len(found) > 1]


def dates_still_true(old: Entry, new: Entry) -> bool:
    """Whether text written with the old dates is still right after the change."""
    return all(
        x is None or (y is not None and _not_after(x, y) and _not_after(y, x))
        for x, y in ((old.start_date, new.start_date), (_end(old), _end(new)))
    )
