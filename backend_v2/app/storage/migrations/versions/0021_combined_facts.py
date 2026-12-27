"""Remember how facts were combined, so it can be undone."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("facts", sa.Column("combined_into", sa.Uuid()))
    op.add_column("facts", sa.Column("before_combining", JSONB()))
    op.add_column("links", sa.Column("combined_from", sa.Uuid()))


def downgrade() -> None:
    op.drop_column("links", "combined_from")
    op.drop_column("facts", "before_combining")
    op.drop_column("facts", "combined_into")
