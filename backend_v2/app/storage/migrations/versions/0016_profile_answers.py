"""Add profile_answers, with row-level security."""

from alembic import op
import sqlalchemy as sa

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "profile_answers",
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("field", sa.String(), nullable=False),
        sa.Column("value", sa.String(), nullable=False),
        sa.Column("shared", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["owners.id"], name="fk_profile_answers_owner_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("owner_id", "field", name="pk_profile_answers"),
    )
    op.execute("ALTER TABLE profile_answers ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY profile_answers_owner ON profile_answers
        USING (owner_id = public.current_owner_id())
        WITH CHECK (owner_id = public.current_owner_id())
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON profile_answers TO taars_app")


def downgrade() -> None:
    op.drop_table("profile_answers")
