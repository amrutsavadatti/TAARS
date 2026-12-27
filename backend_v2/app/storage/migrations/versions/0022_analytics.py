"""Mark the owner's preview questions, and remember how questions group."""

from alembic import op
import sqlalchemy as sa

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Left empty on earlier turns: whether they were previews isn't known.
    op.add_column("messages", sa.Column("preview", sa.Boolean()))
    op.alter_column("messages", "preview", server_default=sa.text("false"))
    # The visitor question this one means the same as.
    op.add_column("messages", sa.Column("topic", sa.String()))


def downgrade() -> None:
    op.drop_column("messages", "topic")
    op.drop_column("messages", "preview")
