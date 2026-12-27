"""Let an owner replace their chat key."""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The app can't read or write api_keys. This does only the one thing: it
    # swaps an owner's chat key, and can't touch an owner key.
    op.execute(
        """
        CREATE FUNCTION public.replace_chat_key(for_owner uuid, new_key_hash text) RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
            DELETE FROM public.api_keys WHERE owner_id = for_owner AND kind = 'chat';
            INSERT INTO public.api_keys (owner_id, kind, key_hash)
            VALUES (for_owner, 'chat', new_key_hash);
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION public.replace_chat_key(uuid, text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.replace_chat_key(uuid, text) TO taars_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.replace_chat_key(uuid, text)")
