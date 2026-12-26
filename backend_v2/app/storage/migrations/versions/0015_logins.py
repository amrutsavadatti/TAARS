"""Add email and password logins for owners."""

from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

# Each runs with the migration role's rights, so the search_path is pinned and
# table names are written in full. The app can't read either table itself.
FUNCTIONS = {
    "find_login(text)": """
        CREATE FUNCTION public.find_login(wanted_email text)
        RETURNS TABLE (owner_id uuid, password_hash varchar)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
            SELECT o.id, o.password_hash FROM public.owners AS o
            WHERE o.email = wanted_email AND o.password_hash IS NOT NULL
        $$
    """,
    "create_login_session(uuid, text, interval)": """
        CREATE FUNCTION public.create_login_session(
            for_owner uuid, new_token_hash text, lifetime interval
        ) RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
            DELETE FROM public.login_sessions WHERE owner_id = for_owner AND expires_at <= now();
            INSERT INTO public.login_sessions (owner_id, token_hash, expires_at)
            VALUES (for_owner, new_token_hash, now() + lifetime);
        $$
    """,
    "find_login_session(text)": """
        CREATE FUNCTION public.find_login_session(wanted_hash text)
        RETURNS TABLE (owner_id uuid, name varchar, email varchar)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
            SELECT o.id, o.name, o.email
            FROM public.login_sessions AS s JOIN public.owners AS o ON o.id = s.owner_id
            WHERE s.token_hash = wanted_hash AND s.expires_at > now()
        $$
    """,
    "delete_login_session(text)": """
        CREATE FUNCTION public.delete_login_session(wanted_hash text) RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$ DELETE FROM public.login_sessions WHERE token_hash = wanted_hash $$
    """,
}


def upgrade() -> None:
    op.add_column("owners", sa.Column("email", sa.String(), nullable=True))
    op.add_column("owners", sa.Column("password_hash", sa.String(), nullable=True))
    op.create_unique_constraint("uq_owners_email", "owners", ["email"])

    op.create_table(
        "login_sessions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["owners.id"], name="fk_login_sessions_owner_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_login_sessions"),
        sa.UniqueConstraint("token_hash", name="uq_login_sessions_token_hash"),
    )
    op.create_index("ix_login_sessions_owner_id", "login_sessions", ["owner_id"])
    op.execute("ALTER TABLE login_sessions ENABLE ROW LEVEL SECURITY")

    for signature, definition in FUNCTIONS.items():
        op.execute(definition)
        # Postgres lets every role run a new function unless that is taken away.
        op.execute(f"REVOKE ALL ON FUNCTION public.{signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{signature} TO taars_app")


def downgrade() -> None:
    for signature in FUNCTIONS:
        op.execute(f"DROP FUNCTION public.{signature}")
    op.drop_table("login_sessions")
    op.drop_constraint("uq_owners_email", "owners")
    op.drop_column("owners", "password_hash")
    op.drop_column("owners", "email")
