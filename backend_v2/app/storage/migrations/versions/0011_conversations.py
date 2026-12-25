"""Add the conversations and messages tables, with row-level security."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def _now() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def _id_and_owner() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
    ]


def _protect(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table}_owner ON {table}
        USING (owner_id = public.current_owner_id())
        WITH CHECK (owner_id = public.current_owner_id())
        """
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO taars_app")


def upgrade() -> None:
    op.create_table(
        "conversations",
        *_id_and_owner(),
        sa.Column("session_id", sa.String(), nullable=False),
        _now(),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["owners.id"], name="fk_conversations_owner_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_conversations"),
        sa.UniqueConstraint("owner_id", "session_id", name="uq_conversations_owner_id_session_id"),
        sa.UniqueConstraint("id", "owner_id", name="uq_conversations_id_owner_id"),
    )
    op.create_table(
        "messages",
        *_id_and_owner(),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("question", sa.String(), nullable=False),
        sa.Column("answer", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("evidence", postgresql.ARRAY(sa.Uuid()), nullable=False),
        _now(),
        sa.CheckConstraint(
            "status IN ('SUPPORTED', 'PARTIAL', 'UNANSWERABLE')",
            name=op.f("ck_messages_status"),
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id", "owner_id"],
            ["conversations.id", "conversations.owner_id"],
            name="fk_messages_conversation",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_messages"),
    )
    op.create_index("ix_messages_owner_id", "messages", ["owner_id"])
    op.create_index(
        "ix_messages_conversation_id_number", "messages", ["conversation_id", "number"]
    )
    _protect("conversations")
    _protect("messages")


def downgrade() -> None:
    op.drop_table("messages")
    op.drop_table("conversations")
