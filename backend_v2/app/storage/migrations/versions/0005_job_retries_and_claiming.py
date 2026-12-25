"""Add retry details to ingestion_jobs, and the functions the job runner needs."""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ingestion_jobs",
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    # A retry waits until this time.
    op.add_column(
        "ingestion_jobs",
        sa.Column(
            "run_after", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.add_column("ingestion_jobs", sa.Column("error", sa.String(), nullable=True))
    # For recording results, which happens with the owner set, so the policy applies.
    op.execute("GRANT UPDATE ON ingestion_jobs TO taars_app")

    # The runner has to find work before it knows whose it is. Like
    # find_api_key, these run with the migration role's rights and return
    # only IDs, never document content.

    # SKIP LOCKED: two runners asking at once never get the same job.
    op.execute(
        """
        CREATE FUNCTION public.claim_next_job()
        RETURNS TABLE (id uuid, owner_id uuid, document_id uuid, attempts integer)
        LANGUAGE sql VOLATILE SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $$
            UPDATE public.ingestion_jobs AS j
            SET status = 'running', attempts = j.attempts + 1
            WHERE j.id = (
                SELECT q.id FROM public.ingestion_jobs AS q
                WHERE q.status = 'queued' AND q.run_after <= now()
                ORDER BY q.created_at, q.id
                LIMIT 1
                FOR UPDATE SKIP LOCKED
            )
            RETURNING j.id, j.owner_id, j.document_id, j.attempts
        $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION public.requeue_interrupted_jobs(max_attempts integer)
        RETURNS void
        LANGUAGE sql VOLATILE SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $$
            UPDATE public.ingestion_jobs
            SET status = CASE WHEN attempts < max_attempts THEN 'queued' ELSE 'failed' END,
                error = CASE WHEN attempts < max_attempts THEN NULL
                             ELSE 'Processing was interrupted too many times.' END,
                run_after = now()
            WHERE status = 'running'
        $$
        """
    )
    for function in ("claim_next_job()", "requeue_interrupted_jobs(integer)"):
        op.execute(f"REVOKE ALL ON FUNCTION public.{function} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{function} TO taars_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.requeue_interrupted_jobs(integer)")
    op.execute("DROP FUNCTION public.claim_next_job()")
    op.execute("REVOKE UPDATE ON ingestion_jobs FROM taars_app")
    op.drop_column("ingestion_jobs", "error")
    op.drop_column("ingestion_jobs", "run_after")
    op.drop_column("ingestion_jobs", "attempts")
