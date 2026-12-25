"""Classifying sample documents. All of them are made up.

A fake model gives the replies, so these check what the model is asked and how
its reply is read, not how good the real model's labels are.
"""

import asyncio
from pathlib import Path

import pytest

from app.ingestion.classify import MAX_CHARS, SYSTEM_PROMPT, classify
from app.ingestion.parse import parse_file
from app.ingestion.parse.blocks import Block
from tests.fakes import FakeLLM

SAMPLES = Path(__file__).parent / "samples"


def label(reply: str, filename: str = "notes.txt") -> str:
    blocks = parse_file(filename, (SAMPLES / filename).read_bytes())
    return asyncio.run(classify(FakeLLM(reply), filename, blocks))


@pytest.mark.parametrize(
    "filename, expected",
    [
        ("resume.md", "resume"),
        ("project.md", "project"),
        ("article.md", "article"),
        ("notes.txt", "notes"),
    ],
)
def test_the_models_label_is_returned(filename, expected):
    assert label(expected, filename) == expected


@pytest.mark.parametrize("reply", ["Resume", " resume.\n", "**resume**", "Label: resume"])
def test_a_label_with_extras_around_it_is_read(reply):
    assert label(reply) == "resume"


@pytest.mark.parametrize("reply", ["", "cover letter", "resumes", "not a resume, just notes"])
def test_an_unclear_reply_becomes_other(reply):
    assert label(reply) == "other"


def test_the_model_sees_the_filename_and_the_documents_structure():
    llm = FakeLLM("resume")
    blocks = parse_file("resume.md", (SAMPLES / "resume.md").read_bytes())

    asyncio.run(classify(llm, "resume.md", blocks))

    ((system, user),) = llm.calls
    assert system == SYSTEM_PROMPT
    assert "Filename: resume.md" in user
    assert "## Experience" in user
    assert "- Led a team of four" in user


def test_only_the_start_of_a_long_document_is_sent():
    llm = FakeLLM("notes")

    asyncio.run(classify(llm, "long.txt", [Block("paragraph", "word " * 10_000)]))

    ((_, user),) = llm.calls
    assert len(user) < MAX_CHARS + 100
    assert user.endswith("</document>")
