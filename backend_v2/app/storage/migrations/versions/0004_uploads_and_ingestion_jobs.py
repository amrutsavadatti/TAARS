"""Add upload details to documents, and create the ingestion_jobs table."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("content_hash", sa.String(), nullable=False))
    op.add_column("documents", sa.Column("size_bytes", sa.Integer(), nullable=False))
    op.create_unique_constraint(
        "uq_documents_owner_id_content_hash", "documents", ["owner_id", "content_hash"]
    )
    # Lets a job refer to a document and its owner together.
    op.create_unique_constraint("uq_documents_id_owner_id", "documents", ["id", "owner_id"])

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(), server_default=sa.text("'queued'"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed')", name="ck_ingestion_jobs_status"
        ),
        # Both columns together: Postgres ignores row-level security when it
        # checks a foreign key, so document_id alone could point at another
        # owner's document.
        sa.ForeignKeyConstraint(
            ["document_id", "owner_id"],
            ["documents.id", "documents.owner_id"],
            name="fk_ingestion_jobs_document",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ingestion_jobs"),
    )
    op.create_index("ix_ingestion_jobs_document_id", "ingestion_jobs", ["document_id"])

    op.execute("ALTER TABLE ingestion_jobs ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY ingestion_jobs_owner ON ingestion_jobs
        USING (owner_id = public.current_owner_id())
        WITH CHECK (owner_id = public.current_owner_id())
        """
    )
    op.execute("GRANT SELECT, INSERT ON ingestion_jobs TO taars_app")


def downgrade() -> None:
    op.drop_table("ingestion_jobs")
    op.drop_constraint("uq_documents_id_owner_id", "documents")
    op.drop_constraint("uq_documents_owner_id_content_hash", "documents")
    op.drop_column("documents", "size_bytes")
    op.drop_column("documents", "content_hash")
