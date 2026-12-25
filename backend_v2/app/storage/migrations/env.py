"""Alembic environment. Migrations run as the admin role."""

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import Settings
from app.storage.models import Base

# Tests pass their own database URL; the command line uses the settings.
url = context.config.get_main_option("sqlalchemy.url") or Settings().admin_database_url

engine = create_engine(url, poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
