"""Add approval to documents, and exclusion to what was extracted from them."""

from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

TABLES = ("facts", "links", "chunks")


def upgrade() -> None:
    op.add_column("documents", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    for table in TABLES:
        op.add_column(
            table,
            sa.Column("excluded", sa.Boolean(), server_default=sa.false(), nullable=False),
        )


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "excluded")
    op.drop_column("documents", "approved_at")
