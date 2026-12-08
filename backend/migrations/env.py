"""Alembic environment for the Air Pollution App database.

The database URL is built from the same DB_* environment variables as the
application. Alembic manages only the three core tables:

    public.stations
    public.pollutants
    public.measurements

Supabase schemas (auth, realtime, storage, extensions) and the RAG table
public.documents are deliberately out of scope.
"""
from __future__ import annotations

import os
import sys
import urllib.parse
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine, pool

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# override=False matters: an explicit DB_NAME=... on the command line must win
# over the value in .env, so a scratch database can be targeted without editing
# the environment file.
load_dotenv(ROOT / ".env", override=False)

from backend.database.db_models import Base  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

MANAGED_TABLES = frozenset({"stations", "pollutants", "measurements"})
target_metadata = Base.metadata


def _database_url() -> str:
    """Build the SQLAlchemy URL from the DB_* environment variables."""
    required = ("DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT", "DB_NAME")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(
            "Missing database environment variables: " + ", ".join(missing)
        )

    password = urllib.parse.quote(os.environ["DB_PASSWORD"], safe="")
    return (
        f"postgresql://{os.environ['DB_USER']}:{password}"
        f"@{os.environ['DB_HOST']}:{os.environ['DB_PORT']}/{os.environ['DB_NAME']}"
    )


def include_name(name, type_, parent_names):
    """Limit reflection to the tables Alembic owns."""
    if type_ == "table":
        schema = parent_names.get("schema_name")
        return schema in (None, "public") and name in MANAGED_TABLES
    return True


def include_object(obj, name, type_, reflected, compare_to):
    """Keep autogenerate away from Supabase schemas and RAG tables."""
    if type_ == "table":
        schema = obj.schema or "public"
        return schema == "public" and name in MANAGED_TABLES
    return True


def _configure(**kwargs) -> None:
    context.configure(
        target_metadata=target_metadata,
        include_name=include_name,
        include_object=include_object,
        compare_type=True,
        **kwargs,
    )


def run_migrations_offline() -> None:
    """Render migrations as SQL without connecting to a database."""
    _configure(
        url=_database_url(),
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Apply migrations against a live database."""
    engine = create_engine(_database_url(), poolclass=pool.NullPool)

    with engine.connect() as connection:
        _configure(connection=connection)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
