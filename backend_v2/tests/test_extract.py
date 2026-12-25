"""Facts and links from sample documents. All of them are made up.

A fake model proposes the facts, so these check what code does with them.
"""

import asyncio
import json
from pathlib import Path

import pytest

from app.ingestion import extract as module
from app.ingestion.extract import ModelReply, extract
from app.ingestion.parse import parse_file
from app.ingestion.parse.blocks import Block, Link
from tests.fakes import FakeLLM

SAMPLES = Path(__file__).parent / "samples"
RESUME = parse_file("resume.md", (SAMPLES / "resume.md").read_bytes())


def block_of(text: str) -> int:
    return next(n for n, block in enumerate(RESUME) if text in block.text)


def fact(kind, title, source_block=0, **values) -> dict:
    return {"kind": kind, "title": title, "source_block": source_block, **values}


def run(facts, blocks=RESUME, document_type="resume", reply=None):
    llm = FakeLLM("", reply or json.dumps({"facts": facts}))
    return asyncio.run(extract(llm, blocks, document_type, "resume.md"))


def test_facts_from_a_sample_resume_point_back_to_the_right_text():
    found = run(
        [
            fact("role", "Senior Engineer", block_of("Northwind"), organization="Northwind Labs",
                 start_date="2022", end_date="present"),
            fact("role", "Engineer", block_of("Contoso"), organization="Contoso",
                 start_date="2019", end_date="2022", skills=["Python"]),
            fact("education", "BSc Computer Science", block_of("BSc"),
                 organization="Example University", end_date="2019"),
            fact("skill", "Kubernetes", block_of("Kubernetes")),
        ]
    )

    assert [(f.title, f.source_text) for f in found.facts] == [
        ("Senior Engineer", "Senior Engineer, Northwind Labs (2022 - present)"),
        ("Engineer", "Engineer, Contoso (2019 - 2022)"),
        ("BSc Computer Science", "BSc Computer Science, Example University, 2019"),
        ("Kubernetes", "Python, PostgreSQL, Kubernetes"),
    ]
    senior, engineer = found.facts[:2]
    assert (senior.start_date, senior.end_date, senior.is_current) == ("2022", None, True)
    assert (engineer.end_date, engineer.is_current, engineer.skills) == ("2022", False, ["Python"])


@pytest.mark.parametrize("cited", [0, 999, -1])
def test_a_wrong_block_number_is_corrected(cited):
    (found,) = run([fact("role", "Engineer", cited, organization="Contoso")]).facts

    # "Engineer" alone is also in the intro and the other job title.
    assert "Engineer" in found.source_text


def test_what_the_document_does_not_say_is_dropped():
    found = run(
        [
            fact("skill", "Rust", block_of("Kubernetes")),
            fact("role", "Director", 2, organization="Globex"),
            fact("role", "Engineer", block_of("Contoso"), organization="Contoso",
                 skills=["Python", "Rust", "Kubernetes"], start_date="last spring"),
        ]
    )

    (engineer,) = found.facts
    # Kubernetes is in the resume, but not under this job.
    assert engineer.skills == ["Python"]
    assert engineer.start_date is None


def test_a_skill_inside_a_longer_word_does_not_count():
    blocks = [Block("paragraph", "JavaScript and C++")]

    found = run([fact("skill", "Java"), fact("skill", "C"), fact("skill", "C++")], blocks, "other")

    assert [f.title for f in found.facts] == ["C++"]


def test_a_project_write_up_can_name_its_skills_anywhere():
    blocks = parse_file("project.md", (SAMPLES / "project.md").read_bytes())

    (project,) = run(
        [fact("project", "Parcel Tracker", skills=["FastAPI", "PostgreSQL"])], blocks, "project"
    ).facts

    assert project.skills == ["FastAPI", "PostgreSQL"]


def test_repeated_facts_are_merged():
    contoso = block_of("Contoso")
    found = run(
        [
            fact("role", "Engineer", contoso, organization="Contoso", skills=["Python"]),
            fact("role", "engineer", contoso, organization="Contoso"),
        ]
    )

    assert [f.skills for f in found.facts] == [["Python"]]


def test_a_badly_formed_fact_does_not_lose_the_others():
    found = run([{"kind": "hobby", "title": "Chess"}, fact("skill", "Python", 11)])

    assert [f.title for f in found.facts] == ["Python"]


@pytest.mark.parametrize("reply", ["not json", '["a list"]', '{"facts": "none"}'])
def test_an_unusable_reply_raises_so_the_job_is_retried(reply):
    with pytest.raises(ValueError):
        run([], reply=reply)


def test_a_reply_in_a_code_fence_is_read():
    reply = f'```json\n{json.dumps({"facts": [fact("skill", "Python", 11)]})}\n```'

    assert len(run([], reply=reply).facts) == 1


def test_links_are_attached_to_the_entry_they_appear_in():
    link = lambda name: Link(name, f"https://example.com/{name}")
    blocks = [
        Block("paragraph", "profile", links=(link("profile"),)),
        Block("heading", "Projects", 2),
        Block("heading", "Parcel Tracker", 3, (link("repo"),)),
        Block("paragraph", "See the demo.", links=(link("demo"),)),
        Block("heading", "Tide Clock", 3),
        Block("paragraph", "See the video.", links=(link("video"), link("demo"))),
    ]
    facts = [fact("project", "Parcel Tracker", 2), fact("project", "Tide Clock", 4)]

    found = run(facts, blocks)

    titles = [f.title for f in found.facts]
    assert [(k.text, None if k.fact is None else titles[k.fact]) for k in found.links] == [
        ("profile", None),
        ("repo", "Parcel Tracker"),
        ("demo", "Parcel Tracker"),  # listed once
        ("video", "Tide Clock"),
    ]


def test_links_are_collected_even_when_there_are_no_facts():
    blocks = [Block("paragraph", "repo", links=(Link("repo", "https://example.com/r"),))]

    found = run([], blocks)

    assert [(k.url, k.fact) for k in found.links] == [("https://example.com/r", None)]


def test_a_long_document_is_read_in_pieces_without_losing_blocks(monkeypatch):
    monkeypatch.setattr(module, "WINDOW_CHARS", 100)
    llm = FakeLLM("")

    asyncio.run(extract(llm, RESUME, "resume", "resume.md"))

    assert len(llm.calls) > 1
    sent = "".join(user for _, user in llm.calls)
    assert all(f"[{number}] " in sent for number in range(len(RESUME)))


def test_the_model_is_asked_to_fill_in_every_field():
    fields = ModelReply.model_json_schema()["$defs"]["ModelFact"]

    assert set(fields["required"]) == set(fields["properties"])


def test_an_employer_or_date_the_entry_does_not_state_is_dropped():
    (engineer,) = run(
        [
            fact("role", "Engineer", block_of("Contoso"), organization="Globex",
                 start_date="2015", end_date="present"),
        ]
    ).facts

    assert (engineer.organization, engineer.start_date, engineer.is_current) == (None, None, False)


def test_another_jobs_employer_and_dates_are_not_borrowed():
    (senior,) = run(
        [
            fact("role", "Senior Engineer", block_of("Northwind"), organization="Contoso",
                 start_date="2019"),
        ]
    ).facts

    assert (senior.organization, senior.start_date) == (None, None)


@pytest.mark.parametrize(
    "written, reported, kept",
    [
        ("Aug 2021", "2021-08", "2021-08"),
        ("August, 2021", "2021-08", "2021-08"),
        ("Sept 2021", "2021-09", "2021-09"),
        ("08/2021", "2021-08", "2021-08"),
        ("2021-08", "2021-08", "2021-08"),
        ("2021", "2021-08", "2021"),  # the month was made up
        ("Jun - Aug 2021", "2021-06", "2021"),
        ("Aug 2021", "2012-08", None),
        ("20215 users", "2021", None),
    ],
)
def test_a_date_is_kept_only_as_far_as_the_text_states_it(written, reported, kept):
    blocks = [Block("paragraph", f"Engineer, {written}")]

    (engineer,) = run([fact("role", "Engineer", start_date=reported)], blocks).facts

    assert engineer.start_date == kept
