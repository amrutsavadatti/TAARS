"""Create the api_keys table and the function the app uses to look up a key."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "api_keys",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("key_hash", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("kind IN ('chat', 'owner')", name="ck_api_keys_kind"),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["owners.id"], name="fk_api_keys_owner_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_api_keys"),
        sa.UniqueConstraint("key_hash", name="uq_api_keys_key_hash"),
    )
    op.create_index("ix_api_keys_owner_id", "api_keys", ["owner_id"])

    # A key has to be looked up before the owner is known. The app role gets no
    # access to the table, only this function, which needs the exact hash.
    # SECURITY DEFINER runs it with the migration role's rights, so the
    # search_path is pinned and the table name is written in full.
    op.execute(
        """
        CREATE FUNCTION public.find_api_key(wanted_hash text)
        RETURNS TABLE (owner_id uuid, kind varchar)
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $$
            SELECT k.owner_id, k.kind FROM public.api_keys AS k WHERE k.key_hash = wanted_hash
        $$
        """
    )
    # Postgres lets every role run a new function unless that is taken away.
    op.execute("REVOKE ALL ON FUNCTION public.find_api_key(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.find_api_key(text) TO taars_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.find_api_key(text)")
    op.drop_table("api_keys")
