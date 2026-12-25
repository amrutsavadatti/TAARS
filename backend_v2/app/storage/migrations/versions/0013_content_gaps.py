"""Add content_gaps, with row-level security."""

from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "content_gaps",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("question", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["owners.id"], name="fk_content_gaps_owner_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_content_gaps"),
    )
    op.create_index("ix_content_gaps_owner_id", "content_gaps", ["owner_id"])
    op.execute("ALTER TABLE content_gaps ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY content_gaps_owner ON content_gaps
        USING (owner_id = public.current_owner_id())
        WITH CHECK (owner_id = public.current_owner_id())
        """
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON content_gaps TO taars_app")


def downgrade() -> None:
    op.drop_table("content_gaps")
