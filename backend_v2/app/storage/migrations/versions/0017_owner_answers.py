"""Add owner_answers, with row-level security."""

from alembic import op
from pgvector.sqlalchemy import VECTOR
import sqlalchemy as sa

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "owner_answers",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("question", sa.String(), nullable=False),
        sa.Column("answer", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("embedding", VECTOR(1536), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["owners.id"], name="fk_owner_answers_owner_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_owner_answers"),
    )
    op.create_index("ix_owner_answers_owner_id", "owner_answers", ["owner_id"])
    op.execute("ALTER TABLE owner_answers ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY owner_answers_owner ON owner_answers
        USING (owner_id = public.current_owner_id())
        WITH CHECK (owner_id = public.current_owner_id())
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON owner_answers TO taars_app")


def downgrade() -> None:
    op.drop_table("owner_answers")
