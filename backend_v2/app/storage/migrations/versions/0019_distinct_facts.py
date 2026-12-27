"""Remember which similar facts the owner says are different things."""

from alembic import op
import sqlalchemy as sa

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "distinct_facts",
        sa.Column("first_id", sa.Uuid(), nullable=False),
        sa.Column("second_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        # Both facts must be the same owner's, and go with them.
        sa.ForeignKeyConstraint(
            ["first_id", "owner_id"],
            ["facts.id", "facts.owner_id"],
            name="fk_distinct_facts_first",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["second_id", "owner_id"],
            ["facts.id", "facts.owner_id"],
            name="fk_distinct_facts_second",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("first_id", "second_id", name="pk_distinct_facts"),
    )
    op.create_index("ix_distinct_facts_owner_id", "distinct_facts", ["owner_id"])
    op.execute("ALTER TABLE distinct_facts ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY distinct_facts_owner ON distinct_facts
        USING (owner_id = public.current_owner_id())
        WITH CHECK (owner_id = public.current_owner_id())
        """
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON distinct_facts TO taars_app")


def downgrade() -> None:
    op.drop_table("distinct_facts")
