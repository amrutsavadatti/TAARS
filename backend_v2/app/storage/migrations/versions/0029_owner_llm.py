"""The owner's own language model, if they chose one."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("owner_settings", sa.Column("llm", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("owner_settings", "llm")
