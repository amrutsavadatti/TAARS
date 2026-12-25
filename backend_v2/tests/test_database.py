import asyncio

from alembic import command
from sqlalchemy import create_engine, text

from app.storage.db import create_engine as create_app_engine
from app.storage.db import create_session_factory
from app.storage.models import Owner
from tests.conftest import ADMIN_URL, APP_URL


def test_migrations_build_the_schema_that_the_models_describe(alembic_config, migrated_db):
    # Raises if the models and the migrated database differ.
    command.check(alembic_config)


def test_migrations_can_be_undone_and_applied_again(alembic_config, migrated_db):
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")


def test_an_owner_can_be_saved_and_read_back(migrated_db):
    # Uses the admin role: the app role gets table access with row-level security.
    async def save_and_load() -> Owner:
        engine = create_app_engine(ADMIN_URL)
        sessions = create_session_factory(engine)
        async with sessions.begin() as session:
            owner = Owner(name="Maya Example")
            session.add(owner)
        async with sessions() as session:
            loaded = await session.get(Owner, owner.id)
        await engine.dispose()
        return loaded

    owner = asyncio.run(save_and_load())

    assert owner.name == "Maya Example"
    assert owner.created_at is not None


def test_app_role_is_restricted(migrated_db):
    engine = create_engine(APP_URL)
    with engine.connect() as connection:
        role = connection.execute(
            text(
                "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb "
                "FROM pg_roles WHERE rolname = current_user"
            )
        ).one()
        owned_tables = connection.execute(
            text("SELECT count(*) FROM pg_tables WHERE tableowner = current_user")
        ).scalar_one()
    engine.dispose()

    assert tuple(role) == (False, False, False, False)
    assert owned_tables == 0
