import asyncio
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError

from app import create_owner as create_owner_command
from app import main
from app.api.auth import ChatOwnerId, OwnerId
from app.keys import NewOwner, create_owner, hash_key
from app.storage.db import create_engine as create_async_engine
from app.storage.db import create_session_factory
from tests.conftest import ADMIN_URL, APP_URL


def make_owner(name: str) -> NewOwner:
    async def create() -> NewOwner:
        engine = create_async_engine(ADMIN_URL)
        async with create_session_factory(engine).begin() as session:
            owner = await create_owner(session, name)
        await engine.dispose()
        return owner

    return asyncio.run(create())


@pytest.fixture(scope="module")
def maya(migrated_db) -> NewOwner:
    return make_owner("Maya Example")


@pytest.fixture(scope="module")
def sam(migrated_db) -> NewOwner:
    return make_owner("Sam Example")


@pytest.fixture
def client(migrated_db, monkeypatch):
    """The real startup code and auth, on two routes that exist only for this test."""
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    app = FastAPI(lifespan=main.lifespan)

    @app.get("/chat-only")
    def chat_only(owner_id: ChatOwnerId) -> str:
        return str(owner_id)

    @app.get("/owner-only")
    def owner_only(owner_id: OwnerId) -> str:
        return str(owner_id)

    with TestClient(app) as test_client:
        yield test_client


def with_header(key: str) -> dict[str, str]:
    return {"X-API-Key": key}


def test_each_key_resolves_to_its_own_owner(client, maya, sam):
    for owner in (maya, sam):
        chat = client.get("/chat-only", headers=with_header(owner.chat_key))
        manage = client.get("/owner-only", headers=with_header(owner.owner_key))

        assert chat.json() == str(owner.owner_id)
        assert manage.json() == str(owner.owner_id)


def test_chat_key_is_rejected_on_owner_endpoints(client, maya):
    response = client.get("/owner-only", headers=with_header(maya.chat_key))

    assert response.status_code == 403


def test_owner_key_is_rejected_on_chat_endpoints(client, maya):
    response = client.get("/chat-only", headers=with_header(maya.owner_key))

    assert response.status_code == 403


def test_chat_key_works_in_the_query_string(client, maya):
    response = client.get("/chat-only", params={"api_key": maya.chat_key})

    assert response.json() == str(maya.owner_id)


def test_owner_key_is_not_accepted_in_the_query_string(client, maya):
    response = client.get("/owner-only", params={"api_key": maya.owner_key})

    assert response.status_code == 401


@pytest.mark.parametrize("path", ["/chat-only", "/owner-only"])
@pytest.mark.parametrize("headers", [{}, {"X-API-Key": ""}, {"X-API-Key": "taars_owner_made-up"}])
def test_missing_or_unknown_keys_are_rejected(client, maya, path, headers):
    assert client.get(path, headers=headers).status_code == 401


def test_a_stored_hash_does_not_work_as_a_key(client, maya):
    response = client.get("/owner-only", headers=with_header(hash_key(maya.owner_key)))

    assert response.status_code == 401


def test_only_hashes_are_stored(maya):
    engine = create_engine(ADMIN_URL)
    with engine.connect() as connection:
        stored = connection.execute(
            text("SELECT key_hash FROM api_keys WHERE owner_id = :id"), {"id": maya.owner_id}
        ).scalars()
        hashes = set(stored)
    engine.dispose()

    assert hashes == {hash_key(maya.chat_key), hash_key(maya.owner_key)}


@pytest.mark.parametrize("table", ["api_keys", "owners"])
def test_app_role_cannot_read_the_tables(migrated_db, table):
    engine = create_engine(APP_URL)
    with engine.connect() as connection, pytest.raises(ProgrammingError, match="permission denied"):
        connection.execute(text(f"SELECT * FROM {table}"))
    engine.dispose()


def test_other_roles_cannot_look_up_keys(migrated_db):
    engine = create_engine(ADMIN_URL)
    with engine.connect() as connection:
        allowed = connection.execute(
            text("SELECT has_function_privilege('public', 'find_api_key(text)', 'EXECUTE')")
        ).scalar_one()
    engine.dispose()

    assert allowed is False


def test_command_creates_an_owner_with_working_keys(client, monkeypatch, capsys):
    monkeypatch.setenv("ADMIN_DATABASE_URL", ADMIN_URL)

    create_owner_command.main(["Command Example"])

    output = capsys.readouterr().out
    owner_id = re.search(r"owner_id:\s+(\S+)", output).group(1)
    owner_key = re.search(r"owner key:\s+(\S+)", output).group(1)
    assert client.get("/owner-only", headers=with_header(owner_key)).json() == owner_id
