"""
Alembic migration environment.

target_metadata = None because we use raw SQL operations (op.execute), not
SQLAlchemy ORM models. Alembic manages which revisions have run via the
alembic_version table; we write the SQL by hand.
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None  # raw SQL mode — no ORM Base to reference


def _get_url() -> str:
    # alembic.ini leaves sqlalchemy.url blank; always read from env.
    # This works both locally (export POSTGRES_DSN=...) and in Docker
    # (docker-compose passes POSTGRES_DSN).
    url = config.get_main_option("sqlalchemy.url")
    return url if url else os.environ["POSTGRES_DSN"]


def run_migrations_offline() -> None:
    url = _get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(_get_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
