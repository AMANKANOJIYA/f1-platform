from __future__ import annotations

from typing import AsyncGenerator

import asyncpg

from . import config

_pool: asyncpg.Pool | None = None

# Loaded at startup by lifespan; routes read this module attribute directly.
current_season: int | None = None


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
    """
    FastAPI dependency. Borrows one connection from the pool for the request
    lifetime. The `async with` context manager returns it to the pool after
    the route handler finishes — even on exceptions.

    Why a generator: `yield` suspends here while the route body runs, so
    cleanup (connection return) happens after the response is sent, not before.
    """
    async with _pool.acquire() as conn:
        yield conn
