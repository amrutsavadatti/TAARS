import uuid
import zipfile
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from starlette.requests import Request

from app import main
from app.api import documents
from tests.conftest import ADMIN_URL, APP_URL, make_owner

URL = "/api/v1/documents"
LIMIT = 1000


@pytest.fixture
def client(migrated_db, monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path)
    monkeypatch.setattr(main.settings, "max_upload_bytes", LIMIT)
    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture
def maya(migrated_db):
    return make_owner("Maya Example")


@pytest.fixture
def sam(migrated_db):
    return make_owner("Sam Example")


def upload(client, owner, filename="resume.md", data=b"# Maya\nMade-up resume.", key=None):
    headers = {"X-API-Key": key or owner.owner_key}
    return client.post(URL, headers=headers, files={"file": (filename, data)})


def get(client, owner, path=""):
    return client.get(URL + path, headers={"X-API-Key": owner.owner_key})


def stored_files(folder):
    return [p for p in folder.rglob("*") if p.is_file()]


def job_count(owner) -> int:
    engine = create_engine(ADMIN_URL)
    with engine.connect() as connection:
        count = connection.execute(
            text("SELECT count(*) FROM ingestion_jobs WHERE owner_id = :id"), {"id": owner.owner_id}
        ).scalar_one()
    engine.dispose()
    return count


def docx_bytes() -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


def test_an_upload_is_stored_and_queued(client, maya, tmp_path):
    response = upload(client, maya)

    assert response.status_code == 201
    body = response.json()
    assert (body["status"], body["duplicate"], body["filename"]) == ("queued", False, "resume.md")
    (stored,) = stored_files(tmp_path)
    assert stored.relative_to(tmp_path).as_posix() == f"{maya.owner_id}/{body['id']}/v1/original.md"
    assert job_count(maya) == 1


@pytest.mark.parametrize(
    "filename, data",
    [("a.pdf", b"%PDF-1.7 made up"), ("a.docx", docx_bytes()), ("a.TXT", b"text"),
     ("a.markdown", "caf\u00e9".encode())],
)
def test_each_supported_type_is_accepted(client, maya, filename, data):
    assert upload(client, maya, filename, data).status_code == 201


@pytest.mark.parametrize(
    "filename, data",
    [
        ("a.exe", b"data"),
        ("no-extension", b"data"),
        ("a.pdf", b"not a pdf"),
        ("a.docx", b"not a zip"),
        ("a.txt", b"\xff\xfe binary"),
        ("a.md", b"nul\x00byte"),
        ("a.md", b""),
    ],
)
def test_a_bad_file_is_refused_and_nothing_is_kept(client, maya, tmp_path, filename, data):
    response = upload(client, maya, filename, data)

    assert response.status_code == 422
    assert stored_files(tmp_path) == []
    assert get(client, maya).json() == []


def test_the_size_limit(client, maya, tmp_path):
    assert upload(client, maya, data=b"a" * LIMIT).status_code == 201
    assert upload(client, maya, data=b"b" * (LIMIT + 1)).status_code == 413
    # Far too large: refused from the header, without reading the body.
    assert upload(client, maya, data=b"c" * 200_000).status_code == 413
    assert len(stored_files(tmp_path)) == 1


def test_an_upload_without_a_length_is_refused(client, maya):
    headers = {"X-API-Key": maya.owner_key, "Content-Type": "multipart/form-data; boundary=x"}

    response = client.post(URL, headers=headers, content=iter([b"--x--\r\n"]))

    assert response.status_code == 411


@pytest.mark.parametrize("key, status", [("wrong", 401), ("chat", 403)])
def test_the_body_is_not_read_without_an_owner_key(client, maya, monkeypatch, key, status):
    def fail(*args, **kwargs):
        raise AssertionError("the upload was read")

    monkeypatch.setattr(Request, "form", fail)
    monkeypatch.setattr(Request, "stream", fail)
    keys = {"wrong": "taars_owner_made-up", "chat": maya.chat_key}

    assert upload(client, maya, key=keys[key]).status_code == status


def test_a_repeat_upload_is_recognized(client, maya, tmp_path):
    first = upload(client, maya).json()

    repeat = upload(client, maya, filename="renamed.md")

    assert repeat.status_code == 200
    assert repeat.json() == {**first, "duplicate": True}
    assert len(stored_files(tmp_path)) == 1
    assert job_count(maya) == 1


def test_a_duplicate_that_slips_past_the_first_check_is_still_recognized(
    client, maya, tmp_path, monkeypatch
):
    # Two uploads at once: both look for a duplicate before either has saved.
    first = upload(client, maya).json()
    find = documents._find_duplicate
    calls = []

    async def miss_the_first_time(*args):
        calls.append(args)
        return None if len(calls) == 1 else await find(*args)

    monkeypatch.setattr(documents, "_find_duplicate", miss_the_first_time)

    repeat = upload(client, maya)

    assert repeat.status_code == 200
    assert repeat.json()["id"] == first["id"]
    assert len(stored_files(tmp_path)) == 1


def test_the_same_file_from_two_owners_is_not_a_duplicate(client, maya, sam):
    mayas, sams = upload(client, maya), upload(client, sam)

    assert (mayas.status_code, sams.status_code) == (201, 201)
    assert mayas.json()["id"] != sams.json()["id"]


def test_owners_only_see_their_own_documents(client, maya, sam):
    mayas_id = upload(client, maya).json()["id"]
    upload(client, sam, "sam.md", b"Sam")

    assert [d["filename"] for d in get(client, maya).json()] == ["resume.md"]
    assert get(client, maya, f"/{mayas_id}").json()["status"] == "queued"
    assert get(client, sam, f"/{mayas_id}").status_code == 404
    assert get(client, sam, f"/{uuid.uuid4()}").status_code == 404


def test_folders_are_removed_from_the_shown_filename(client, maya):
    assert upload(client, maya, "../../etc/notes.md").json()["filename"] == "notes.md"


def test_a_job_cannot_point_at_another_owners_document(client, maya, sam):
    mayas_id = upload(client, maya).json()["id"]
    engine = create_engine(APP_URL)

    with pytest.raises(IntegrityError, match="fk_ingestion_jobs_document"):
        with engine.begin() as connection:
            connection.execute(
                text("SELECT set_config('app.owner_id', :id, true)"), {"id": str(sam.owner_id)}
            )
            connection.execute(
                text("INSERT INTO ingestion_jobs (owner_id, document_id) VALUES (:o, :d)"),
                {"o": sam.owner_id, "d": mayas_id},
            )
    engine.dispose()
