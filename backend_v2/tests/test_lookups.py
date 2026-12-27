"""Facts, experience, sections and links, from made-up data. No model is used."""

import asyncio
import uuid
from datetime import UTC, date, datetime

import pytest

from app.retrieval.experience import Duration, calculate_experience
from app.retrieval.facts import lookup_facts
from app.retrieval.links import get_links
from app.retrieval.section import read_section
from app.retrieval.skills import same_skill
from app.storage.db import create_engine, create_session_factory, owner_session
from app.storage.models import EMBEDDING_DIMENSIONS, Document, Fact, Link, StoredChunk
from tests.conftest import APP_URL, make_owner

TODAY = date(2026, 6, 15)


def run(function, *args, **kwargs):
    async def wrapper():
        engine = create_engine(APP_URL)
        try:
            return await function(create_session_factory(engine), *args, **kwargs)
        finally:
            await engine.dispose()

    return asyncio.run(wrapper())


def add(owner, *items, approved=True) -> None:
    """Save a document with these facts, links and chunks."""
    document_id = uuid.uuid4()

    async def save(sessions):
        async with owner_session(sessions, owner.owner_id) as session:
            session.add(
                Document(
                    id=document_id, owner_id=owner.owner_id, filename="n.md",
                    content_hash=str(document_id), size_bytes=1,
                    approved_at=datetime.now(UTC) if approved else None,
                )
            )
            await session.flush()
            for kind in (Fact, StoredChunk, Link):  # links refer to facts
                for item in items:
                    if isinstance(item, kind):
                        item.owner_id, item.document_id = owner.owner_id, document_id
                        session.add(item)
                await session.flush()

    run(save)


def fact(kind, title, organization=None, start=None, end=None, skills=(), **values) -> Fact:
    return Fact(
        id=uuid.uuid4(), kind=kind, title=title, organization=organization, start_date=start,
        end_date=end, is_current=values.pop("current", False), skills=list(skills),
        source_block=0, source_text=title, **values,
    )


def chunk(position, content, context="Resume: M > Experience", excluded=False) -> StoredChunk:
    return StoredChunk(
        id=uuid.uuid4(), position=position, context=context, content=content,
        first_block=position, last_block=position, excluded=excluded,
        embedding=[1.0] * EMBEDDING_DIMENSIONS,
    )


def link(url, text, fact_id=None) -> Link:
    return Link(url=url, text=text, fact_id=fact_id, source_block=0)


@pytest.fixture
def owner(migrated_db):
    return make_owner("Maya Example")


def titles(facts) -> list[str]:
    return [f.title for f in facts]


@pytest.mark.parametrize(
    "one, other, same",
    [
        ("C++", "cpp", True),
        ("Postgres", "PostgreSQL", True),
        ("k8s", "Kubernetes", True),
        ("C", "C++", False),
        ("C#", "C++", False),
        ("Java", "JavaScript", False),
    ],
)
def test_other_names_for_a_skill_are_recognized(one, other, same):
    assert same_skill(one, other) is same


def test_facts_are_listed_completely_and_newest_first(owner):
    add(
        owner,
        fact("role", "Engineer", "Contoso", "2019", "2022", ["cpp"]),
        fact("role", "Senior Engineer", "Northwind Labs", "2022", current=True),
        fact("project", "Parcel Tracker", skills=["C++"]),
        fact("skill", "C++"),
    )

    assert titles(run(lookup_facts, owner.owner_id, kind="role")) == ["Senior Engineer", "Engineer"]
    assert sorted(titles(run(lookup_facts, owner.owner_id, skill="C++"))) == [
        "C++", "Engineer", "Parcel Tracker",
    ]
    assert titles(run(lookup_facts, owner.owner_id, organization="northwind")) == ["Senior Engineer"]
    assert run(lookup_facts, owner.owner_id, skill="Rust") == []


def test_the_same_fact_from_two_documents_is_listed_once(owner):
    add(owner, fact("role", "Engineer", "Contoso", "2019", "2022", ["Java"]))
    add(owner, fact("role", "engineer", "contoso", "2019-03", "2022-08", ["Python"]))

    (found,) = run(lookup_facts, owner.owner_id)

    assert found.start_date == "2019-03"
    assert sorted(found.skills) == ["Java", "Python"]


def test_only_live_facts_of_this_owner_are_returned(owner):
    sam = make_owner("Sam Example")
    add(owner, fact("skill", "Python"), fact("skill", "Excluded", excluded=True))
    add(owner, fact("skill", "Unapproved"), approved=False)
    add(sam, fact("skill", "Sams"))

    assert titles(run(lookup_facts, owner.owner_id)) == ["Python"]


def experience(owner, **kwargs):
    return run(calculate_experience, owner.owner_id, today=TODAY, **kwargs)


def test_dates_with_months_give_an_exact_duration(owner):
    add(owner, fact("role", "Engineer", "A", "2021-08", "2024-05", ["Python"]))

    assert experience(owner, skill="python").work == Duration(34, 34)


def test_dates_with_only_years_give_a_range(owner):
    add(owner, fact("role", "Engineer", "A", "2019", "2022", ["Python"]))

    # From December 2019 to January 2022, up to all of 2019 through 2022.
    assert experience(owner, skill="Python").work == Duration(26, 48)


def test_overlapping_jobs_are_not_counted_twice(owner):
    add(
        owner,
        fact("role", "Engineer", "A", "2020-01", "2020-12", ["Python"]),
        fact("role", "Consultant", "B", "2020-07", "2021-06", ["Python"]),
    )

    assert experience(owner, skill="Python").work == Duration(18, 18)


def test_a_current_job_runs_until_today_and_projects_are_separate(owner):
    add(
        owner,
        fact("role", "Engineer", "A", "2026-01", skills=["Python"], current=True),
        fact("project", "Tracker", start="2015-01", end="2024-12", skills=["Python"]),
    )

    result = experience(owner, skill="Python")

    assert result.work == Duration(6, 6)
    assert result.projects == Duration(120, 120)


@pytest.mark.parametrize(
    "start, end",
    [(None, "2022"), ("2020", None), (None, None), ("2030", "2031"), ("2022", "2019")],
)
def test_dates_that_cannot_be_used_are_reported_not_guessed(owner, start, end):
    add(owner, fact("role", "Engineer", "A", start, end, ["Python"]))

    result = experience(owner, skill="Python")

    assert result.work == Duration(0, 0)
    assert titles(result.undated) == ["Engineer"] and result.listed


def test_a_skill_that_is_only_listed_has_no_duration(owner):
    add(owner, fact("skill", "Python"), fact("education", "BSc", "U", "2015", "2019", ["Python"]))

    listed, missing = experience(owner, skill="Python"), experience(owner, skill="Rust")

    assert (listed.listed, listed.work, listed.counted) == (True, Duration(), ())
    assert missing.listed is False


def test_experience_in_a_role(owner):
    add(
        owner,
        fact("role", "Senior Engineer", "A", "2022-01", "2022-12"),
        fact("role", "Engineering Manager", "B", "2020-01", "2020-12"),
    )

    assert experience(owner, role="engineer").work == Duration(12, 12)


def test_time_at_an_employer_counts_no_other_job_with_the_same_title(owner):
    add(
        owner,
        fact("role", "Senior Engineer", "Northwind", "2023-01", "2023-12"),
        fact("role", "Engineer", "Lumen", "2020-01", "2021-12"),
    )
    add(owner, fact("role", "Engineer", "Lumen", "2020-01", "2021-12"))  # another document

    at_lumen = experience(owner, organization="lumen")

    assert at_lumen.work == Duration(24, 24)
    assert experience(owner, role="engineer").work == Duration(36, 36)
    assert experience(owner, role="engineer", organization="Northwind").work == Duration(12, 12)


@pytest.mark.parametrize("kwargs", [{}, {"skill": "Python", "role": "engineer"}])
def test_experience_needs_a_skill_or_a_role(owner, kwargs):
    with pytest.raises(ValueError):
        experience(owner, **kwargs)


def test_a_section_is_read_with_its_live_neighbors(owner):
    chunks = [
        chunk(0, "intro", "Resume: M"),
        chunk(1, "first job"),
        chunk(2, "second job"),
        chunk(3, "third job"),
        chunk(4, "skills", "Resume: M > Skills"),
    ]
    add(owner, *chunks)
    ids = [c.id for c in chunks]

    def read(position):
        return [c.content for c in run(read_section, owner.owner_id, ids[position])]

    assert read(2) == ["first job", "second job", "third job"]
    assert read(1) == ["first job", "second job"]  # the intro is another section
    assert read(3) == ["second job", "third job"]


def test_excluded_and_other_owners_sections_cannot_be_read(owner):
    sam = make_owner("Sam Example")
    mine = [chunk(0, "shown"), chunk(1, "hidden", excluded=True)]
    theirs, draft = chunk(0, "sam's"), chunk(0, "draft")
    add(owner, *mine)
    add(sam, theirs)
    add(owner, draft, approved=False)

    assert [c.content for c in run(read_section, owner.owner_id, mine[0].id)] == ["shown"]
    for chunk_id in (mine[1].id, theirs.id, draft.id, uuid.uuid4()):
        assert run(read_section, owner.owner_id, chunk_id) == []


def test_links_come_with_titles_and_never_urls(owner):
    project = fact("project", "Parcel Tracker")
    add(
        owner,
        project,
        link("https://github.com/maya/parcels", "github.com/maya/parcels", project.id),
        link("https://example.com/demo", "Live demo", project.id),
        link("https://maya.example.com", "https://maya.example.com"),
        link("https://example.com/cv", "see www.example.com/cv"),
    )

    found = run(get_links, owner.owner_id)

    assert sorted((i.title, i.about or "") for i in found) == [
        ("GitHub page", "Parcel Tracker"),
        ("Live demo", "Parcel Tracker"),
        ("Web page", ""),
        ("Web page", ""),
    ]
    assert not any("http" in str(i) or "example.com" in str(i) for i in found)
    about = run(get_links, owner.owner_id, "parcel tracker")
    assert sorted(i.title for i in about) == ["GitHub page", "Live demo"]


def test_links_of_excluded_facts_and_other_owners_are_left_out(owner):
    sam = make_owner("Sam Example")
    hidden = fact("project", "Secret", excluded=True)
    add(owner, hidden, link("https://example.com/s", "secret", hidden.id))
    add(sam, link("https://example.com/sam", "sam's"))

    assert run(get_links, owner.owner_id) == []
