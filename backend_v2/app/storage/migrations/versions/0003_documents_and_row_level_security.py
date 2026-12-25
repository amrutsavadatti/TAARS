"""Create the documents table and turn on row-level security."""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["owners.id"], name="fk_documents_owner_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_documents"),
    )
    op.create_index("ix_documents_owner_id", "documents", ["owner_id"])

    # The owner of the current transaction, or NULL if none is set. A setting
    # made for one transaction reads as '' afterwards on the same connection,
    # hence nullif. NULL matches no row.
    op.execute(
        """
        CREATE FUNCTION public.current_owner_id() RETURNS uuid
        LANGUAGE sql STABLE
        AS $$ SELECT nullif(current_setting('app.owner_id', true), '')::uuid $$
        """
    )

    # USING limits the rows that can be read, changed or deleted.
    # WITH CHECK limits the rows that can be written.
    op.execute("ALTER TABLE documents ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY documents_owner ON documents
        USING (owner_id = public.current_owner_id())
        WITH CHECK (owner_id = public.current_owner_id())
        """
    )
    # Not TRUNCATE: it would ignore the policy.
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON documents TO taars_app")

    # The app has no access to these two. With no policy, row-level security
    # also hides every row if access is ever granted by mistake.
    op.execute("ALTER TABLE owners ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE api_keys ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.execute("ALTER TABLE api_keys DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE owners DISABLE ROW LEVEL SECURITY")
    op.drop_table("documents")
    op.execute("DROP FUNCTION public.current_owner_id()")
