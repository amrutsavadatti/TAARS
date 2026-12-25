"""Add the facts and links tables, with row-level security."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def _id_and_owner() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
    ]


def _belongs_to_document(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["document_id", "owner_id"],
        ["documents.id", "documents.owner_id"],
        name=f"fk_{table}_document",
        ondelete="CASCADE",
    )


def _protect(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table}_owner ON {table}
        USING (owner_id = public.current_owner_id())
        WITH CHECK (owner_id = public.current_owner_id())
        """
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO taars_app")


def upgrade() -> None:
    op.create_table(
        "facts",
        *_id_and_owner(),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("organization", sa.String(), nullable=True),
        sa.Column("start_date", sa.String(), nullable=True),
        sa.Column("end_date", sa.String(), nullable=True),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("skills", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("summary", sa.String(), nullable=True),
        sa.Column("source_block", sa.Integer(), nullable=False),
        sa.Column("source_text", sa.String(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('role', 'project', 'skill', 'education', 'achievement')",
            name=op.f("ck_facts_kind"),
        ),
        _belongs_to_document("facts"),
        sa.PrimaryKeyConstraint("id", name="pk_facts"),
        sa.UniqueConstraint("id", "owner_id", name="uq_facts_id_owner_id"),
    )
    op.create_table(
        "links",
        *_id_and_owner(),
        sa.Column("fact_id", sa.Uuid(), nullable=True),
        sa.Column("url", sa.String(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("source_block", sa.Integer(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        _belongs_to_document("links"),
        sa.ForeignKeyConstraint(
            ["fact_id", "owner_id"],
            ["facts.id", "facts.owner_id"],
            name="fk_links_fact",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_links"),
    )
    for table, column in (
        ("facts", "owner_id"),
        ("facts", "document_id"),
        ("links", "owner_id"),
        ("links", "document_id"),
        ("links", "fact_id"),
    ):
        op.create_index(f"ix_{table}_{column}", table, [column])
    _protect("facts")
    _protect("links")


def downgrade() -> None:
    op.drop_table("links")
    op.drop_table("facts")
