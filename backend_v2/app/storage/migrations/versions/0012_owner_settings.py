"""Add owner_settings, with row-level security."""

from alembic import op
import sqlalchemy as sa

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Separate from owners, which the app is not allowed to read.
    op.create_table(
        "owner_settings",
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("answer_logistics", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["owners.id"], name="fk_owner_settings_owner_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("owner_id", name="pk_owner_settings"),
    )
    op.execute("ALTER TABLE owner_settings ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY owner_settings_owner ON owner_settings
        USING (owner_id = public.current_owner_id())
        WITH CHECK (owner_id = public.current_owner_id())
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON owner_settings TO taars_app")


def downgrade() -> None:
    op.drop_table("owner_settings")
