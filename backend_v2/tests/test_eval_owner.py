"""The made-up eval owner's files are usable. No model is used."""

import json
import re

from app.ingestion.chunk import chunk_document
from app.ingestion.parse import parse_file
from app.profile import BY_KEY, clean
from evals.load import DOCUMENTS, HERE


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
