import asyncio
import json
import time
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app import main
from app.ingestion import pipeline, queue, runner
from app.ingestion.errors import PermanentError
from app.storage.db import create_engine as create_async_engine
from app.storage.db import create_session_factory, owner_session
from app.storage.models import Document
from tests.conftest import ADMIN_URL, APP_URL, make_owner
from tests.fakes import FakeLLM


def admin(sql: str, **params) -> list:
    engine = create_engine(ADMIN_URL)
    with engine.begin() as connection:
        result = connection.execute(text(sql), params)
        rows = result.all() if result.returns_rows else []
    engine.dispose()
    return rows


def job_row(document_id):
    (row,) = admin(
        "SELECT status, attempts, error FROM ingestion_jobs WHERE document_id = :id",
        id=document_id,
    )
    return tuple(row)


def run(scenario):
    """Run an async scenario with database sessions for the app role."""

    async def main_():
        engine = create_async_engine(APP_URL)
        try:
            return await scenario(create_session_factory(engine))
        finally:
            await engine.dispose()

    return asyncio.run(main_())


@pytest.fixture
def owner(migrated_db):
    admin("DELETE FROM ingestion_jobs")  # the queue is shared by all owners
    return make_owner("Maya Example")


def add_job(owner) -> uuid.UUID:
    """A document with a queued job. Returns the document's ID."""
    document_id = uuid.uuid4()

    async def scenario(sessions):
        async with owner_session(sessions, owner.owner_id) as session:
            session.add(
                Document(
                    id=document_id,
                    owner_id=owner.owner_id,
                    filename="notes.md",
                    content_hash=str(document_id),
                    size_bytes=1,
                )
            )
            await session.flush()
            queue.enqueue(session, owner.owner_id, document_id)

    run(scenario)
    return document_id


def processor(*errors):
    """A fake pipeline that raises each error in turn, then succeeds."""
    remaining = list(errors)
    seen = []

    async def process(job, *_):
        seen.append(job)
        if remaining:
            raise remaining.pop(0)

    process.seen = seen
    return process


def drain(process, retry_seconds=0) -> None:
    async def scenario(sessions):
        while await runner.run_next(sessions, process, retry_seconds) is not None:
            pass

    run(scenario)


def test_a_job_runs_to_completion(owner):
    document_id = add_job(owner)
    process = processor()

    drain(process)

    assert job_row(document_id) == ("done", 1, None)
    (job,) = process.seen
    assert (job.owner_id, job.document_id) == (owner.owner_id, document_id)


def test_jobs_are_taken_oldest_first(owner):
    documents = [add_job(owner), add_job(owner), add_job(owner)]
    process = processor()

    drain(process)

    assert [job.document_id for job in process.seen] == documents


def test_a_failed_job_is_retried(owner):
    document_id = add_job(owner)

    drain(processor(RuntimeError("first"), RuntimeError("second")))

    assert job_row(document_id) == ("done", 3, None)


def test_after_three_attempts_a_job_fails_with_a_plain_reason(owner):
    document_id = add_job(owner)
    process = processor(*[RuntimeError("internal detail")] * 5)

    drain(process)

    assert job_row(document_id) == ("failed", 3, "Processing failed unexpectedly.")
    assert len(process.seen) == 3


def test_a_permanent_error_is_not_retried(owner):
    document_id = add_job(owner)

    drain(processor(PermanentError("The PDF is encrypted.")))

    assert job_row(document_id) == ("failed", 1, "The PDF is encrypted.")


def test_a_retry_waits_before_running_again(owner):
    document_id = add_job(owner)
    process = processor(RuntimeError("temporary"))

    drain(process, retry_seconds=60)

    assert job_row(document_id) == ("queued", 1, None)
    assert len(process.seen) == 1


def test_an_interrupted_job_is_queued_again_and_the_attempt_counts(owner):
    document_id = add_job(owner)

    async def claim_then_stop(sessions):
        await queue.claim_next(sessions)  # and the process dies here

    for attempt in (1, 2):
        run(claim_then_stop)
        run(queue.requeue_interrupted)
        assert job_row(document_id) == ("queued", attempt, None)

    run(claim_then_stop)
    run(queue.requeue_interrupted)
    assert job_row(document_id) == ("failed", 3, "Processing was interrupted too many times.")


def test_two_claims_at_once_never_get_the_same_job(owner):
    documents = {add_job(owner), add_job(owner)}

    async def scenario(sessions):
        return await asyncio.gather(*(queue.claim_next(sessions) for _ in range(4)))

    jobs = [job for job in run(scenario) if job]

    assert sorted(job.document_id for job in jobs) == sorted(documents)


def test_a_job_locked_by_someone_else_is_skipped(owner):
    first, second = add_job(owner), add_job(owner)
    engine = create_engine(ADMIN_URL)

    with engine.begin() as connection:
        connection.execute(
            text("SELECT 1 FROM ingestion_jobs WHERE document_id = :id FOR UPDATE"), {"id": first}
        )
        job = run(queue.claim_next)
    engine.dispose()

    assert job.document_id == second


def test_after_a_database_error_it_works_again_when_next_asked(owner, monkeypatch):
    document_id = add_job(owner)
    complete = queue.complete
    calls = []

    async def lose_the_first_result(sessions, job):
        calls.append(job)
        if len(calls) == 1:
            raise ConnectionError("database gone")
        await complete(sessions, job)

    monkeypatch.setattr(queue, "complete", lose_the_first_result)

    async def scenario(sessions):
        asked = asyncio.Event()
        loop = asyncio.create_task(
            runner.run_when_asked(sessions, processor(), asked, retry_seconds=0)
        )
        async with asyncio.timeout(5):
            asked.set()
            while not calls:
                await asyncio.sleep(0.01)
            asked.set()
            while job_row(document_id)[0] != "done":
                await asyncio.sleep(0.01)
        loop.cancel()

    run(scenario)

    assert job_row(document_id) == ("done", 2, None)


def test_one_request_also_sees_the_retries_through(owner):
    document_id = add_job(owner)
    process = processor(RuntimeError("busy"), RuntimeError("busy"))

    async def scenario(sessions):
        await runner.drain(sessions, process, 0.05)

    run(scenario)

    assert job_row(document_id) == ("done", 3, None)


@pytest.mark.parametrize("function", ["claim_next_job()", "requeue_interrupted_jobs(integer)"])
def test_other_roles_cannot_use_the_queue_functions(migrated_db, function):
    ((allowed,),) = admin(
        "SELECT has_function_privilege('public', :function, 'EXECUTE')", function=function
    )

    assert allowed is False


# The whole path through the running app.


@pytest.fixture
def embedded_app(owner, monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path)
    monkeypatch.setattr(main.settings, "ingestion_mode", "embedded")


def upload(client, owner) -> str:
    response = client.post(
        "/api/v1/documents",
        headers={"X-API-Key": owner.owner_key},
        files={"file": ("notes.md", b"Made-up notes.")},
    )
    press_process(client, owner)
    return response.json()["id"]


def press_process(client, owner) -> None:
    response = client.post("/api/v1/documents/process", headers={"X-API-Key": owner.owner_key})
    assert response.status_code == 202


def wait_for_status(client, owner, document_id, status) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        body = client.get(
            f"/api/v1/documents/{document_id}", headers={"X-API-Key": owner.owner_key}
        ).json()
        if body["status"] == status:
            return body
        time.sleep(0.01)
    raise AssertionError(f"still {body['status']}, expected {status}")


def test_the_api_processes_an_upload(embedded_app, owner):
    with TestClient(main.app) as client:
        document_id = upload(client, owner)

        assert wait_for_status(client, owner, document_id, "done")["error"] is None


def test_the_owner_sees_why_a_job_failed(embedded_app, owner, monkeypatch):
    monkeypatch.setattr(pipeline, "process_document", processor(PermanentError("Encrypted.")))

    with TestClient(main.app) as client:
        document_id = upload(client, owner)

        assert wait_for_status(client, owner, document_id, "failed")["error"] == "Encrypted."


def test_a_job_survives_a_restart(embedded_app, owner, monkeypatch):
    async def never_finishes(job, *_):
        await asyncio.sleep(60)

    with monkeypatch.context() as patch:
        patch.setattr(pipeline, "process_document", never_finishes)
        with TestClient(main.app) as client:
            document_id = upload(client, owner)
            wait_for_status(client, owner, document_id, "running")
        # Leaving the block shuts the app down in the middle of the job.
    assert job_row(document_id) == ("running", 1, None)

    with TestClient(main.app) as client:
        press_process(client, owner)
        wait_for_status(client, owner, document_id, "done")

    assert job_row(document_id) == ("done", 2, None)


def test_an_upload_is_given_a_document_type(embedded_app, owner):
    with TestClient(main.app) as client:
        document_id = upload(client, owner)

        body = wait_for_status(client, owner, document_id, "done")

    assert body["document_type"] == "notes"


def test_a_file_without_text_fails_with_a_reason(embedded_app, owner):
    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/documents",
            headers={"X-API-Key": owner.owner_key},
            files={"file": ("empty.md", b"<!-- nothing to see -->")},
        )

        press_process(client, owner)
        body = wait_for_status(client, owner, response.json()["id"], "failed")

    assert body["error"] == "No text was found in this file."
    assert body["document_type"] is None


def test_facts_and_links_are_saved_and_a_rerun_does_not_duplicate_them(
    embedded_app, owner, monkeypatch
):
    reply = json.dumps(
        {"facts": [{"kind": "project", "title": "Parcel Tracker", "source_block": 0}]}
    )
    monkeypatch.setattr(main, "create_llm", lambda settings: FakeLLM("project", reply))

    def rows():
        return admin(
            "SELECT f.title, f.source_text, l.url FROM facts f "
            "JOIN links l ON l.fact_id = f.id WHERE f.owner_id = :owner",
            owner=owner.owner_id,
        )

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/documents",
            headers={"X-API-Key": owner.owner_key},
            files={"file": ("p.md", b"# Parcel Tracker\n\n[Code](https://example.com/code)")},
        )
        press_process(client, owner)
        wait_for_status(client, owner, response.json()["id"], "done")
        expected = [("Parcel Tracker", "Parcel Tracker", "https://example.com/code")]
        assert rows() == expected

        admin("UPDATE ingestion_jobs SET status = 'queued'")
        press_process(client, owner)
        wait_for_status(client, owner, response.json()["id"], "done")

    assert rows() == expected


def test_chunks_are_stored_and_a_rerun_does_not_duplicate_them(embedded_app, owner):
    def rows():
        return admin(
            "SELECT position, context, content, vector_dims(embedding), "
            "search @@ plainto_tsquery('english', 'queues') "
            "FROM chunks WHERE owner_id = :owner ORDER BY position",
            owner=owner.owner_id,
        )

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/documents",
            headers={"X-API-Key": owner.owner_key},
            files={"file": ("n.md", b"# Ideas\n\nTry a queue.\n\n# Chores\n\nDentist.")},
        )
        press_process(client, owner)
        wait_for_status(client, owner, response.json()["id"], "done")
        # "queues" finds "queue", so the keyword index uses English word forms.
        expected = [
            (0, "Notes: n > Ideas", "Try a queue.", 1536, True),
            (1, "Notes: n > Chores", "Dentist.", 1536, False),
        ]
        assert [tuple(row) for row in rows()] == expected

        admin("UPDATE ingestion_jobs SET status = 'queued'")
        press_process(client, owner)
        wait_for_status(client, owner, response.json()["id"], "done")

    assert [tuple(row) for row in rows()] == expected


def test_nothing_is_processed_until_asked(embedded_app, owner):
    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/documents",
            headers={"X-API-Key": owner.owner_key},
            files={"file": ("notes.md", b"Made-up notes.")},
        )
        time.sleep(0.2)

        assert job_row(response.json()["id"]) == ("queued", 0, None)
