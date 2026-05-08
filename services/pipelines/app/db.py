from __future__ import annotations

from typing import AsyncGenerator

import asyncpg

from . import config

_pool: asyncpg.Pool | None = None


async def init_pool() -> None:
    global _pool
    _pool = await asyncpg.create_pool(
        config.get_db_dsn(),
        min_size=2,
        max_size=config.POSTGRES_POOL_SIZE,
    )


async def close_pool() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


async def get_db() -> AsyncGenerator[asyncpg.Connection, None]:
    """FastAPI dependency — borrows one connection from the pool per request."""
    async with _pool.acquire() as conn:
        yield conn
