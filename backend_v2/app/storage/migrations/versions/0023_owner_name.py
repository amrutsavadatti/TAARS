"""Let an owner read and change their name, which now has one home."""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The app can't read or write owners. These do only the name.
    op.execute(
        """
        CREATE FUNCTION public.owner_name(for_owner uuid) RETURNS varchar
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$ SELECT name FROM public.owners WHERE id = for_owner $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION public.set_owner_name(for_owner uuid, new_name text) RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$ UPDATE public.owners SET name = new_name WHERE id = for_owner $$
        """
    )
    for function in ("owner_name(uuid)", "set_owner_name(uuid, text)"):
        op.execute(f"REVOKE ALL ON FUNCTION public.{function} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{function} TO taars_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.set_owner_name(uuid, text)")
    op.execute("DROP FUNCTION public.owner_name(uuid)")
