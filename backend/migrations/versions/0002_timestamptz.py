"""Change measurements.measured_at to timestamptz.

Revision ID: 0002_timestamptz
Revises: 0001_baseline
Create Date: 2026-12-08

Existing naive timestamps are interpreted as Europe/Ljubljana local wall time,
which is how ARSO publishes air-quality measurements.

Deployment note: application code must attach ZoneInfo("Europe/Ljubljana") to
air-quality timestamps in the same window as this migration. A naive datetime
sent to a timestamptz column is interpreted in the session time zone (UTC in
the container), which would shift every value by one or two hours.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002_timestamptz"
down_revision: Union[str, Sequence[str], None] = "0001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Convert measured_at to timestamptz, treating old values as Ljubljana time."""
    op.alter_column(
        "measurements",
        "measured_at",
        existing_type=sa.DateTime(timezone=False),
        type_=sa.DateTime(timezone=True),
        existing_nullable=False,
        postgresql_using="measured_at AT TIME ZONE 'Europe/Ljubljana'",
    )


def downgrade() -> None:
    """Convert measured_at back to a naive local timestamp."""
    op.alter_column(
        "measurements",
        "measured_at",
        existing_type=sa.DateTime(timezone=True),
        type_=sa.DateTime(timezone=False),
        existing_nullable=False,
        postgresql_using="measured_at AT TIME ZONE 'Europe/Ljubljana'",
    )
