"""The owner's colours for the chat widget."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("owner_settings", sa.Column("widget_colors", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("owner_settings", "widget_colors")
