"""Add the document type, set by the classifier."""

from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("document_type", sa.String(), nullable=True))
    op.create_check_constraint(
        op.f("ck_documents_document_type"),
        "documents",
        "document_type IN ('resume', 'project', 'article', 'notes', 'other')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_documents_document_type"), "documents")
    op.drop_column("documents", "document_type")
