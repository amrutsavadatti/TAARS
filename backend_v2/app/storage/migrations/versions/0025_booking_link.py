"""The owner's link for booking a video chat."""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("owner_settings", sa.Column("booking_url", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("owner_settings", "booking_url")
