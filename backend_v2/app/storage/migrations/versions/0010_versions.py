"""Let a document replace another one once approved."""

from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("replaces_id", sa.Uuid(), nullable=True))
    op.add_column(
        "documents",
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.create_unique_constraint("uq_documents_replaces_id", "documents", ["replaces_id"])
    op.create_foreign_key(
        "fk_documents_replaces",
        "documents",
        "documents",
        ["replaces_id", "owner_id"],
        ["id", "owner_id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("fk_documents_replaces", "documents")
    op.drop_constraint("uq_documents_replaces_id", "documents")
    op.drop_column("documents", "version")
    op.drop_column("documents", "replaces_id")
