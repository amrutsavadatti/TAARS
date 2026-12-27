"""Let someone create their own account."""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The app can't add owners. This does only that, and only with a login.
    op.execute(
        """
        CREATE FUNCTION public.create_account(
            new_name text, new_email text, new_password_hash text
        ) RETURNS uuid
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
            INSERT INTO public.owners (name, email, password_hash)
            VALUES (new_name, new_email, new_password_hash)
            RETURNING id
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION public.create_account(text, text, text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.create_account(text, text, text) TO taars_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.create_account(text, text, text)")
