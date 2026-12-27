"""Database fixtures. Tests that use them need `docker compose up -d --wait`."""

import asyncio
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app import main
from app.keys import NewOwner, create_owner
from app.storage.db import create_engine as create_async_engine
from app.storage.db import create_session_factory
from tests.fakes import FakeEmbedder, FakeLLM

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Fixed here, not read from settings, because the test database gets dropped.
SERVER = "localhost:5433"
TEST_DB = "taars_v2_test"
ADMIN_SERVER_URL = f"postgresql+psycopg://taars_admin:taars_admin@{SERVER}/postgres"
ADMIN_URL = f"postgresql+psycopg://taars_admin:taars_admin@{SERVER}/{TEST_DB}"
APP_URL = f"postgresql+psycopg://taars_app:taars_app@{SERVER}/{TEST_DB}"


@pytest.fixture(autouse=True)
def no_job_loop(monkeypatch):
    """Tests that start the app must not process jobs unless they ask to.

    Without this, a test would work through the development database's queue.
    """
    monkeypatch.setattr(main.settings, "ingestion_mode", "external")


@pytest.fixture(autouse=True)
def no_shared_valkey(monkeypatch):
    """Nothing listens here, so the app counts in memory and leaves no keys behind."""
    monkeypatch.setattr(main.settings, "valkey_url", "redis://localhost:1/0")


@pytest.fixture(autouse=True)
def login_throttle_on(monkeypatch):
    """Whatever .env says, tests run with the lockout as deployed."""
    monkeypatch.setattr(main.settings, "login_throttle", True)


@pytest.fixture(autouse=True)
def no_tracing(monkeypatch):
    """Whatever .env says, no test sends anything to LangSmith."""
    monkeypatch.setattr(main.settings, "trace_chat", False)


@pytest.fixture(autouse=True)
def no_real_models(monkeypatch):
    """The app gets fake models, so no test can call a real one."""
    monkeypatch.setattr(main, "create_llm", lambda settings: FakeLLM("notes"))
    monkeypatch.setattr(main, "create_embedder", lambda settings: FakeEmbedder())


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    """An empty test database, plus the Alembic config that points at it."""
    server = create_engine(ADMIN_SERVER_URL, isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {TEST_DB}"))
    server.dispose()

    config = Config(BACKEND_DIR / "alembic.ini")
    config.set_main_option("sqlalchemy.url", ADMIN_URL)
    return config


@pytest.fixture(scope="session")
def migrated_db(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")


def make_owner(name: str) -> NewOwner:
    async def create() -> NewOwner:
        engine = create_async_engine(ADMIN_URL)
        async with create_session_factory(engine).begin() as session:
            owner = await create_owner(session, name)
        await engine.dispose()
        return owner

    return asyncio.run(create())


def key(owner) -> dict:
    """The request header that carries this owner's key."""
    return {"X-API-Key": owner.owner_key}
