"""The made-up eval owner's files are usable. No model is used."""

import json
import re
import tomllib
from collections import Counter

from app.ingestion.chunk import chunk_document
from app.ingestion.parse import parse_file
from app.profile import BY_KEY, clean
from evals.load import DOCUMENTS, HERE
from evals.retrieval import missing_from


def test_every_document_can_be_read_and_split():
    files = sorted(DOCUMENTS.glob("*.md"))

    assert len(files) == 5
    for path in files:
        assert chunk_document(parse_file(path.name, path.read_bytes()), "resume", path.name), path.name


def test_the_profile_is_one_the_app_would_accept():
    data = json.loads((HERE / "owner.json").read_text())

    for key, answer in data["profile"].items():
        assert clean(BY_KEY[key], answer["value"]) == answer["value"], key


def test_no_address_could_belong_to_anyone():
    text = "\n".join(p.read_text() for p in [*DOCUMENTS.glob("*.md"), HERE / "owner.json"])

    hosts = re.findall(r"https?://([^/\s\"]+)", text) + re.findall(r"@([\w.-]+\w)", text)
    assert hosts and set(hosts) == {"example.com"}


def test_the_questions_are_complete_and_point_at_real_sources():
    data = tomllib.loads((HERE / "questions.toml").read_text())
    questions = data["question"]
    profile = json.loads((HERE / "owner.json").read_text())["profile"]
    known = {p.name for p in DOCUMENTS.glob("*.md")} | {f"profile:{k}" for k in profile}

    assert Counter(q["category"] for q in questions) == {
        "single": 8, "compound": 8, "list": 5, "conflict": 2,
        "mixed": 5, "refuse": 6, "unknown": 4, "job_fit": 4,
    }
    assert len({q["id"] for q in questions}) == len(questions)
    for q in questions:
        assert q["expect"] in {"answered", "partial", "declined", "unknown", "any"}, q["id"]
        assert q.get("must_say") or q.get("must_not"), q["id"]
        assert set(q.get("sources", [])) <= known | {"own answer"}, q["id"]
        assert not any(word in " ".join(q.get("must_say", [])) for word in data["never"]), q["id"]


def test_what_each_question_needs_is_written_somewhere():
    questions = tomllib.loads((HERE / "questions.toml").read_text())["question"]
    data = json.loads((HERE / "owner.json").read_text())
    material = "\n".join(
        [p.read_text() for p in DOCUMENTS.glob("*.md")]
        + [f["value"] for f in data["profile"].values()]
        + [a["answer"] for a in data["answers"]]
        + ["sponsorship"]
    )

    for q in questions:
        assert ("needs" in q) == ("sources" in q), q["id"]
        assert missing_from(q.get("needs", []), material) == [], q["id"]


def test_a_needed_word_must_start_a_word():
    assert missing_from([["Go"], ["mentor"]], "Mentors people, long ago") == [["Go"]]
