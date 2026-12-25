"""Milestone 1, end to end, with the real models. Two made-up owners.

    uv run python -m scripts.check_milestone1

Needs `docker compose up -d --wait`, and the NVIDIA and OpenAI keys in .env.
It uses its own database and upload folder and removes both afterwards, so
development data is not touched.
"""

import asyncio
import os
import shutil
import sys
import tempfile
import time
from io import BytesIO
from pathlib import Path

from alembic import command
from alembic.config import Config
from docx import Document as WordDocument
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine, make_url, select, text

from app.config import BACKEND_DIR, Settings

DATABASE = "taars_v2_check"
base = Settings()
ADMIN_URL = make_url(base.admin_database_url).set(database=DATABASE)
APP_URL = make_url(base.app_database_url).set(database=DATABASE)
SERVER_URL = ADMIN_URL.set(database="postgres")
UPLOADS = tempfile.mkdtemp(prefix="taars-check-")

# Set before the app is imported, because it reads its settings then.
os.environ.update(
    APP_DATABASE_URL=APP_URL.render_as_string(hide_password=False),
    ADMIN_DATABASE_URL=ADMIN_URL.render_as_string(hide_password=False),
    UPLOAD_DIR=UPLOADS,
    INGESTION_MODE="embedded",
)

from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402
from app.keys import create_owner  # noqa: E402
from app.storage import db, live  # noqa: E402
from app.storage.models import Document, Fact, IngestionJob, Link, StoredChunk  # noqa: E402

PROJECT = b"""# Parcel Tracker

## What I built

A service that shows where parcels are, written with FastAPI and PostgreSQL.
The code is at [the repository](https://example.com/parcel-tracker).

## Results

Calls about missing parcels fell by a third.
"""
NEW_PROJECT = PROJECT.replace(b"fell by a third", b"fell by half")
NOTES = b"notes, tuesday\n\n- sketch the onboarding screens\n- ask about the colour contrast\n"

failures: list[str] = []


def check(description: str, passed: bool, detail: object = "") -> None:
    print(f"  {'ok  ' if passed else 'FAIL'}  {description}")
    if not passed:
        failures.append(description)
        print(f"        got: {detail}")


def word_resume() -> bytes:
    """Section titles are ordinary paragraphs, as in many real resumes."""
    document = WordDocument()
    for text_, style in (
        ("Maya Example", None),
        ("Experience", None),
        ("Senior Engineer, Northwind Labs, 2022 - present", None),
        ("Led a team of four building the billing service", "List Bullet"),
        ("Engineer, Contoso, 2019 - 2022", None),
        ("Built the deployment tool in Python", "List Bullet"),
        ("Education", None),
        ("BSc Computer Science, Example University, 2019", None),
        ("Skills", None),
        ("Python, PostgreSQL, Kubernetes", None),
    ):
        document.add_paragraph(text_, style=style)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def pdf_resume() -> bytes:
    buffer = BytesIO()
    page = canvas.Canvas(buffer)
    for y, text_, size, font in (
        (780, "Sam Example", 20, "Helvetica-Bold"),
        (740, "Experience", 13, "Helvetica-Bold"),
        (720, "Product Designer, Fabrikam, 2020 - present", 10, "Helvetica-Bold"),
        (702, "• Designed the checkout flow in Figma", 10, "Helvetica"),
        (670, "Education", 13, "Helvetica-Bold"),
        (650, "BA Design, Sample College, 2020", 10, "Helvetica"),
    ):
        page.setFont(font, size)
        page.drawString(50, y, text_)
    page.save()
    return buffer.getvalue()


def recreate_database(create: bool) -> None:
    server = create_engine(SERVER_URL, isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)"))
        if create:
            connection.execute(text(f"CREATE DATABASE {DATABASE}"))
    server.dispose()
    if create:
        config = Config(BACKEND_DIR / "alembic.ini")
        config.set_main_option("sqlalchemy.url", os.environ["ADMIN_DATABASE_URL"])
        command.upgrade(config, "head")


def run(scenario):
    """Run something against the database with its own connections."""

    async def wrapper():
        engine = db.create_engine(os.environ["APP_DATABASE_URL"])
        try:
            return await scenario(db.create_session_factory(engine))
        finally:
            await engine.dispose()

    return asyncio.run(wrapper())


def new_owner(name: str):
    async def create():
        engine = db.create_engine(os.environ["ADMIN_DATABASE_URL"])
        async with db.create_session_factory(engine).begin() as session:
            owner = await create_owner(session, name)
        await engine.dispose()
        return owner

    return asyncio.run(create())


def live_content(owner) -> tuple[str, list[str], list[str]]:
    """What visitors could see: all chunk text, fact organizations and titles, URLs."""

    async def read(sessions):
        async with db.owner_session(sessions, owner.owner_id) as session:
            chunks = await session.scalars(live.live_chunks(owner.owner_id))
            facts = await session.scalars(live.live_facts(owner.owner_id))
            links = await session.scalars(live.live_links(owner.owner_id))
            return (
                "\n".join(c.content for c in chunks),
                [f"{f.organization} {f.title}" for f in facts],
                [k.url for k in links],
            )

    return run(read)


def owners_in_unfiltered_queries(owner) -> set:
    """Row-level security alone: every table, with no owner filter in the query."""

    async def read(sessions):
        found = set()
        async with db.owner_session(sessions, owner.owner_id) as session:
            for model in (Document, IngestionJob, Fact, Link, StoredChunk):
                found |= set(await session.scalars(select(model.owner_id)))
        return found

    return run(read)


class Api:
    def __init__(self, client: TestClient, owner) -> None:
        self.client = client
        self.headers = {"X-API-Key": owner.owner_key}

    def call(self, method: str, path: str = "", **kwargs):
        return self.client.request(
            method, f"/api/v1/documents{path}", headers=self.headers, **kwargs
        )

    def upload(self, name: str, data: bytes, replaces: str = "") -> str:
        path = f"/{replaces}/versions" if replaces else ""
        response = self.call("POST", path, files={"file": (name, data)})
        response.raise_for_status()
        return response.json()["id"]

    def processed(self, document_id: str) -> dict:
        """Wait for the job to finish and return the document with its content."""
        deadline = time.monotonic() + 600
        while True:
            document = self.call("GET", f"/{document_id}").json()
            if document["status"] in ("done", "failed"):
                return document
            if time.monotonic() > deadline:
                raise TimeoutError(f"{document['filename']} is still {document['status']}")
            time.sleep(1)


def walk_through(client: TestClient) -> None:
    maya_owner, sam_owner = new_owner("Maya Example"), new_owner("Sam Example")
    maya, sam = Api(client, maya_owner), Api(client, sam_owner)

    print("\nUpload and process (four formats)")
    ids = {}
    for key, api, name, data, expected in (
        ("resume", maya, "resume.docx", word_resume(), "resume"),
        ("project", maya, "parcel.md", PROJECT, "project"),
        ("sam_resume", sam, "resume.pdf", pdf_resume(), "resume"),
        ("sam_notes", sam, "notes.txt", NOTES, "notes"),
    ):
        ids[key] = api.upload(name, data)
        document = ids[key + "_detail"] = api.processed(ids[key])
        check(f"{name} is processed", document["status"] == "done", document["error"])
        check(f"{name} is labelled {expected}", document["document_type"] == expected,
              document["document_type"])
        check(f"{name} has chunks", bool(document["chunks"]))

    print("\nFacts and links point back to the text")
    facts = ids["resume_detail"]["facts"]
    roles = {f["organization"]: f for f in facts if f["kind"] == "role"}
    check("both of Maya's jobs are found", {"Northwind Labs", "Contoso"} <= set(roles), set(roles))
    if "Contoso" in roles:
        job = roles["Contoso"]
        check("with the right dates", (job["start_date"], job["end_date"]) == ("2019", "2022"), job)
        check("and the text they came from", "Contoso" in job["source_text"], job["source_text"])
    check("the current job is marked current",
          roles.get("Northwind Labs", {}).get("is_current") is True)
    urls = [link["url"] for link in ids["project_detail"]["links"]]
    check("the project's link is found", urls == ["https://example.com/parcel-tracker"], urls)
    orgs = [f["organization"] for f in ids["sam_resume_detail"]["facts"]]
    check("Sam's job is found in the PDF", "Fabrikam" in orgs, orgs)

    print("\nReview and approval")
    check("nothing is live before approval", live_content(maya_owner) == ("", [], []))
    contoso = next(c for c in ids["resume_detail"]["chunks"] if "Contoso" in c["content"])
    maya.call("PATCH", f"/{ids['resume']}/chunks/{contoso['id']}", json={"excluded": True})
    first = ids["project_detail"]["chunks"][0]
    edited = maya.call("PATCH", f"/{ids['project']}/chunks/{first['id']}",
                       json={"content": "A made-up parcel tracking service."})
    check("edited text is re-embedded and saved", edited.status_code == 200, edited.text)
    for key, api in (("resume", maya), ("project", maya), ("sam_resume", sam), ("sam_notes", sam)):
        api.call("POST", f"/{ids[key]}/approve").raise_for_status()
    content, titles, links = live_content(maya_owner)
    check("approved content is live", "Northwind Labs" in content and bool(links), content)
    check("the edit is live", "made-up parcel tracking service" in content, content)
    check("the excluded job's text is not", "Contoso" not in content, content)
    check("nor the facts from it", not any("Contoso" in t for t in titles), titles)

    print("\nIsolation between the owners")
    listed = {d["id"] for d in sam.call("GET").json()}
    check("Sam lists only his documents", listed == {ids["sam_resume"], ids["sam_notes"]}, listed)
    target = ids["project"]
    attempts = {
        "read": sam.call("GET", f"/{target}"),
        "approve": sam.call("POST", f"/{target}/approve"),
        "edit": sam.call("PATCH", f"/{target}/chunks/{first['id']}", json={"excluded": True}),
        "replace": sam.call("POST", f"/{target}/versions", files={"file": ("x.md", b"# x")}),
        "delete": sam.call("DELETE", f"/{target}"),
    }
    for name, response in attempts.items():
        check(f"Sam cannot {name} Maya's document", response.status_code == 404, response.text)
    sam_live = " ".join(map(str, live_content(sam_owner)))
    check("Sam's live content holds nothing of Maya's",
          not any(word in sam_live for word in ("Northwind", "Parcel", "parcel")), sam_live)
    for owner, name in ((maya_owner, "Maya"), (sam_owner, "Sam")):
        seen = owners_in_unfiltered_queries(owner)
        check(f"unfiltered queries show {name} only their rows", seen == {owner.owner_id}, seen)

    print("\nNew version")
    new = maya.upload("parcel.md", NEW_PROJECT, replaces=ids["project"])
    maya.processed(new)
    content = live_content(maya_owner)[0]
    check("the old version stays live", "fell by a third" in content and "half" not in content)
    maya.call("POST", f"/{new}/approve").raise_for_status()
    content = live_content(maya_owner)[0]
    check("approval swaps them", "fell by half" in content and "a third" not in content, content)
    check("the old version is gone", maya.call("GET", f"/{ids['project']}").status_code == 404)

    print("\nDeletion")
    for document_id in (ids["resume"], new):
        maya.call("DELETE", f"/{document_id}").raise_for_status()
    check("nothing of Maya's is live", live_content(maya_owner) == ("", [], []))
    check("no rows of hers are left", owners_in_unfiltered_queries(maya_owner) == set())
    left = [p for p in Path(UPLOADS, str(maya_owner.owner_id)).rglob("*") if p.is_file()]
    check("no files of hers are left", left == [], left)
    check("Sam's documents are untouched", len(sam.call("GET").json()) == 2)


def main_() -> None:
    recreate_database(create=True)
    try:
        with TestClient(main.app) as client:
            walk_through(client)
    finally:
        recreate_database(create=False)
        shutil.rmtree(UPLOADS, ignore_errors=True)
    print(f"\n{'All checks passed.' if not failures else f'{len(failures)} check(s) failed.'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main_()
