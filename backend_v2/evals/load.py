"""Set up the made-up eval owner from scratch, the way a real one would be.

    uv run python -m evals.load

Needs the database, and calls the real models. It only ever touches the owner
with the ID below.
"""

import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.config import Settings
from app.keys import create_owner
from app.main import app
from app.storage.db import create_engine, create_session_factory
from app.storage.files import FileRef, LocalFileStorage
from app.storage.models import Document, Owner

OWNER_ID = uuid.UUID("00000000-0000-4000-8000-000000000e7a")
HERE = Path(__file__).parent
DOCUMENTS = HERE / "owner"
WAIT_SECONDS = 300


async def fresh_owner() -> str:
    """Delete the old eval owner with their files, and return the new owner key."""
    settings = Settings()
    storage = LocalFileStorage(settings.upload_dir)
    engine = create_engine(settings.admin_database_url)
    try:
        async with create_session_factory(engine).begin() as session:
            old = await session.execute(
                select(Document.id, Document.version, Document.filename).where(
                    Document.owner_id == OWNER_ID
                )
            )
            for document_id, version, filename in old:
                storage.delete(FileRef.for_upload(OWNER_ID, document_id, version, filename))
            await session.execute(delete(Owner).where(Owner.id == OWNER_ID))
            owner = await create_owner(session, "Rowan Vale", owner_id=OWNER_ID)
    finally:
        await engine.dispose()
    return owner.owner_key


def check(response):
    if response.status_code >= 300:
        sys.exit(f"{response.request.method} {response.request.url.path}: {response.text[:300]}")
    return response.json() if response.content else None


def load() -> None:
    headers = {"X-API-Key": asyncio.run(fresh_owner())}
    data = json.loads((HERE / "owner.json").read_text())
    with TestClient(app) as client:
        waiting = []
        for path in sorted(DOCUMENTS.glob("*.md")):
            with path.open("rb") as file:
                sent = client.post("/api/v1/documents", files={"file": (path.name, file)}, headers=headers)
            waiting.append(check(sent)["id"])
        check(client.post("/api/v1/documents/process", headers=headers))

        deadline = time.monotonic() + WAIT_SECONDS
        for document_id in waiting:
            url = f"/api/v1/documents/{document_id}"
            while (found := check(client.get(url, headers=headers)))["status"] != "done":
                if found["status"] == "failed" or time.monotonic() > deadline:
                    sys.exit(f"{found['filename']}: {found['status']} {found['error'] or ''}")
                time.sleep(2)
            check(client.post(f"{url}/approve", headers=headers))
            print(f"{found['filename']:<18} {len(found['facts'])} facts, "
                  f"{len(found['chunks'])} sections, {len(found['links'])} links")

        check(client.put("/api/v1/profile", json={"fields": data["profile"]}, headers=headers))
        check(client.put("/api/v1/settings", json={"answer_logistics": data["answer_logistics"]}, headers=headers))
        for answer in data["answers"]:
            check(client.post("/api/v1/answers", json=answer, headers=headers))
    print(f"Ready. Owner ID {OWNER_ID}")


if __name__ == "__main__":
    load()
