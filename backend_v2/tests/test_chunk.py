"""Splitting sample documents into chunks. All of them are made up."""

from pathlib import Path

import pytest

from app.ingestion.chunk import MAX_CHARS, OVERLAP_CHARS, chunk_document
from app.ingestion.parse import parse_file
from app.ingestion.parse.blocks import Block, Link
from tests.test_parse_pdf import RESUME, line, make_pdf

SAMPLES = Path(__file__).parent / "samples"


def sample(filename: str, document_type: str):
    blocks = parse_file(filename, (SAMPLES / filename).read_bytes())
    return chunk_document(blocks, document_type, filename)


def heading(text, level=2, links=()):
    return Block("heading", text, level, links)


def paragraph(text, links=()):
    return Block("paragraph", text, links=links)


def bullet(text):
    return Block("list_item", text, 1)


def sentences(topic: str, count: int) -> str:
    return " ".join(f"Made-up sentence {n} about {topic}." for n in range(count))


def test_a_resume_has_one_chunk_for_each_job_and_section():
    chunks = sample("resume.md", "resume")

    assert [c.context for c in chunks] == [
        "Resume: Maya Example",
        "Resume: Maya Example > Experience > Senior Engineer, Northwind Labs (2022 - present)",
        "Resume: Maya Example > Experience > Engineer, Contoso (2019 - 2022)",
        "Resume: Maya Example > Education",
        "Resume: Maya Example > Skills",
    ]
    assert chunks[2].text == "- Built the internal deployment tool in Python"
    assert chunks[1].embedding_text.startswith(chunks[1].context + "\n- Led a team")


def test_a_project_has_one_chunk_for_each_section():
    chunks = sample("project.md", "project")

    assert [c.context for c in chunks] == [
        f"Project: Parcel Tracker > {name}"
        for name in ("The problem", "What I built", "Architecture", "Results")
    ]


def test_an_article_keeps_its_introduction_and_sections_apart():
    chunks = sample("article.md", "article")

    title = "Article: Why I stopped reaching for microservices"
    assert [c.context for c in chunks] == [
        title,
        f"{title} > The cost nobody counts",
        f"{title} > What to do instead",
    ]


def test_short_notes_are_one_chunk():
    (chunk,) = sample("notes.txt", "notes")

    assert chunk.context == "Notes: notes"
    assert chunk.text.startswith("notes, tuesday\n- ask about")


def test_jobs_without_headings_are_still_separated():
    text = b"""MAYA EXAMPLE

maya@example.com

EXPERIENCE

Senior Engineer, Northwind Labs, 2022 - present

- Led a team of four

Engineer, Contoso, 2019 - 2022

- Built the deployment tool

EDUCATION

BSc Computer Science, 2015 - 2018

MSc Computer Science, 2018 - 2019
"""
    chunks = chunk_document(parse_file("cv.txt", text), "resume", "cv.txt")

    assert [(c.context.split(" > ")[-1], c.text) for c in chunks[1:]] == [
        ("EXPERIENCE", "Senior Engineer, Northwind Labs, 2022 - present\n- Led a team of four"),
        ("EXPERIENCE", "Engineer, Contoso, 2019 - 2022\n- Built the deployment tool"),
        ("EDUCATION", "BSc Computer Science, 2015 - 2018"),
        ("EDUCATION", "MSc Computer Science, 2018 - 2019"),
    ]


def test_a_bullet_that_wrapped_does_not_start_a_new_job():
    blocks = [
        heading("Experience"),
        paragraph("Engineer, Example Co"),
        bullet("Replaced a set of scripts that"),
        paragraph("were run by hand"),
    ]

    assert len(chunk_document(blocks, "resume", "cv.pdf")) == 1


def test_a_pdf_resume_is_split_by_section_with_page_numbers():
    second_job = [
        line(290, "Experience", 13, "Helvetica-Bold"),
        line(310, "Engineer, Example Co", font="Helvetica-Bold"),
        line(330, "• Built a job queue", x=60),
        line(355, "Intern, Sample Ltd", font="Helvetica-Bold"),
        line(375, "• Wrote the test suite", x=60),
    ]
    blocks = parse_file("cv.pdf", make_pdf(RESUME, second_job))

    chunks = chunk_document(blocks, "resume", "cv.pdf")

    # SKILLS is in a smaller style than Experience, but is not part of it.
    assert [(c.context, c.page) for c in chunks] == [
        ("Resume: Maya Example", 1),
        ("Resume: Maya Example > Experience", 1),
        ("Resume: Maya Example > SKILLS", 1),
        ("Resume: Maya Example > Experience", 2),
        ("Resume: Maya Example > Experience", 2),
    ]
    assert chunks[-1].text == "Intern, Sample Ltd\n- Wrote the test suite"


def test_subsections_stay_with_their_project_section_when_they_fit():
    blocks = [
        heading("Parcel Tracker", 1),
        heading("Architecture"),
        paragraph("Two parts."),
        heading("Queue", 3),
        paragraph("Holds events."),
        heading("Results"),
        paragraph("Fewer calls."),
    ]

    chunks = chunk_document(blocks, "project", "p.md")

    assert [c.text for c in chunks] == ["Two parts.\n### Queue\nHolds events.", "Fewer calls."]
    assert (chunks[0].first_block, chunks[0].last_block) == (2, 4)


def test_a_long_section_is_split_by_subheading():
    blocks = [
        heading("Parcel Tracker", 1),
        heading("Architecture"),
        heading("Queue", 3),
        paragraph(sentences("the queue", 40)),
        heading("Worker", 3),
        paragraph(sentences("the worker", 40)),
    ]

    chunks = chunk_document(blocks, "project", "p.md")

    assert [c.context.removeprefix("Project: Parcel Tracker > ") for c in chunks] == [
        "Architecture > Queue",
        "Architecture > Worker",
    ]


def test_a_long_paragraph_is_split_at_sentences_with_an_overlap():
    original = sentences("billing", 150)

    chunks = chunk_document([heading("Billing"), paragraph(original)], "article", "a.md")

    assert len(chunks) == 3
    assert all(len(c.text) <= MAX_CHARS for c in chunks)
    assert all(c.text.startswith("Made-up") and c.text.endswith(".") for c in chunks)
    for before, after in zip(chunks, chunks[1:]):
        repeated = after.text.split(". ")[0] + "."
        assert before.text.endswith(repeated) and len(repeated) <= OVERLAP_CHARS
    assert all(f"sentence {n} about" in "".join(c.text for c in chunks) for n in range(150))


def test_paragraphs_are_grouped_up_to_the_limit():
    blocks = [paragraph(sentences(f"topic {n}", 12)) for n in range(10)]

    chunks = chunk_document(blocks, "notes", "n.txt")

    assert 1 < len(chunks) < 10
    assert all(len(c.text) <= MAX_CHARS for c in chunks)


def test_text_without_spaces_is_still_cut_to_size():
    chunks = chunk_document([paragraph("x" * (MAX_CHARS * 2 + 5))], "other", "o.txt")

    assert [len(c.text) <= MAX_CHARS for c in chunks] == [True, True, True]


def test_a_long_table_is_split_between_rows():
    table = Block("table", "\n".join(f"row {n} | a made-up value" for n in range(200)))

    chunks = chunk_document([table], "other", "o.md")

    assert len(chunks) > 1
    assert all(row.startswith("row ") for c in chunks for row in c.text.split("\n"))


def test_tiny_fragments_merge_only_within_a_top_level_section():
    blocks = [
        heading("Ideas", 1),
        heading("Cache", 2),
        paragraph("Maybe."),
        heading("Queue", 2),
        paragraph("Later."),
        heading("Chores", 1),
        paragraph("Dentist."),
    ]

    chunks = chunk_document(blocks, "notes", "n.md")

    assert [(c.context, c.text) for c in chunks] == [
        ("Notes: n > Ideas", "Cache\nMaybe.\nQueue\nLater."),
        ("Notes: n > Chores", "Dentist."),
    ]


@pytest.mark.parametrize("document_type", ["resume", "project", "notes"])
def test_links_stay_with_their_text_and_headings(document_type):
    repo = Link("repo", "https://github.com/maya/parcels")
    demo = Link("demo", "https://example.com/demo")
    blocks = [
        heading("Projects", 1),
        heading("Parcel Tracker", 2, (repo,)),
        paragraph("See the demo.", (demo,)),
        heading("Other", 1),
        paragraph("Nothing."),
    ]

    chunks = chunk_document(blocks, document_type, "p.md")

    assert set(chunks[0].links) == {repo, demo}
    assert chunks[1].links == ()


def test_a_link_in_a_split_paragraph_goes_to_the_piece_that_shows_it():
    link = Link("the write-up", "https://example.com/write-up")
    text = sentences("billing", 100) + " Read the write-up."

    chunks = chunk_document([paragraph(text, (link,))], "article", "a.md")

    assert [bool(c.links) for c in chunks] == [False, True]


def test_headings_with_nothing_under_them_are_kept():
    blocks = [heading("Awards", 1), heading("Skills", 1), paragraph("Python")]

    chunks = chunk_document(blocks, "resume", "cv.txt")

    assert [c.text for c in chunks] == ["# Awards", "Python"]


def test_a_document_with_no_blocks_has_no_chunks():
    assert chunk_document([], "other", "empty.txt") == []


def test_section_titles_without_heading_styles_are_recognized():
    # How a Word resume arrives when its titles are only bold or larger text.
    blocks = [
        paragraph("Maya Example"),
        paragraph("Professional Experience"),
        paragraph("Engineer, Example Co"),
        bullet("Built a job queue"),
        paragraph("Technical Skills:"),
        paragraph("Python, PostgreSQL"),
        paragraph("Education"),
        paragraph("BSc Computer Science, 2019"),
    ]

    chunks = chunk_document(blocks, "resume", "cv.docx")

    assert [(c.context, c.text) for c in chunks] == [
        ("Resume: cv", "Maya Example"),
        ("Resume: cv > Professional Experience", "Engineer, Example Co\n- Built a job queue"),
        ("Resume: cv > Technical Skills:", "Python, PostgreSQL"),
        ("Resume: cv > Education", "BSc Computer Science, 2019"),
    ]
