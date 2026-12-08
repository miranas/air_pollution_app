"""Baseline schema for stations, pollutants and measurements.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-08

This revision describes the production schema as it existed on 2026-12-08,
before the timestamptz migration. It is written by hand from
``pg_dump --schema-only`` rather than autogenerate, because the SQLAlchemy
models do not match the database exactly (bigint vs Integer, real vs Float).

Known differences from the raw production dump:

- the unused legacy sequence ``stations_id_seq`` is not recreated; the table
  uses an identity column, as production does;
- ownership, GRANTs and the ``agent_readonly`` role are environment-specific
  and are not managed by Alembic;
- this baseline is expected to be applied to production with
  ``alembic stamp head`` only, never by running its DDL there.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001_baseline"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the schema that already exists in production."""
    op.create_table(
        "stations",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("station_id", sa.String(length=50), nullable=False),
        sa.Column("station_name", sa.String(length=255), nullable=False),
        sa.Column("latitude", sa.Double(), nullable=True),
        sa.Column("longitude", sa.Double(), nullable=True),
        sa.Column("d96_easting", sa.Double(), nullable=True),
        sa.Column("d96_northing", sa.Double(), nullable=True),
        sa.Column("elevation_meters", sa.Double(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="stations_pkey"),
        sa.UniqueConstraint("station_id", name="stations_station_id_key"),
    )

    op.create_table(
        "pollutants",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("unit", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pollutants_pkey"),
        sa.UniqueConstraint("name", name="pollutants_name_key"),
        comment="pollutants with names and units",
    )

    op.create_table(
        "measurements",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("station_id", sa.BigInteger(), nullable=True),
        sa.Column("pollutant_id", sa.BigInteger(), nullable=True),
        sa.Column("measured_at", sa.DateTime(timezone=False), nullable=False),
        sa.Column("value", sa.REAL(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="measurements_pkey"),
        sa.UniqueConstraint(
            "station_id",
            "pollutant_id",
            "measured_at",
            name="measurements_unique",
        ),
        comment="air pollution measurements",
    )

    op.create_foreign_key(
        "measurements_station_id_fkey",
        "measurements",
        "stations",
        ["station_id"],
        ["id"],
    )
    op.create_foreign_key(
        "measurements_pollutant_id_fkey",
        "measurements",
        "pollutants",
        ["pollutant_id"],
        ["id"],
    )

    op.execute(
        "COMMENT ON COLUMN public.measurements.station_id IS 'station table foreign key'"
    )
    op.execute(
        "COMMENT ON COLUMN public.measurements.pollutant_id IS 'measurments''s table foreign key'"
    )

    # Row-level security and read policies present in production. The stations
    # table has the policy but RLS is disabled there, so it stays disabled here.
    op.execute(
        'CREATE POLICY "Enable read access for all users" '
        "ON public.stations FOR SELECT USING (true)"
    )
    op.execute(
        'CREATE POLICY "Enable read access for all users" '
        "ON public.pollutants FOR SELECT USING (true)"
    )
    op.execute(
        'CREATE POLICY "Enable read access for all users" '
        "ON public.measurements FOR SELECT USING (true)"
    )
    op.execute("ALTER TABLE public.pollutants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.measurements ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    """Drop the tables created by this baseline."""
    op.drop_table("measurements")
    op.drop_table("pollutants")
    op.drop_table("stations")
