"""
Integration test fixtures.

`httpx.ASGITransport` only sends HTTP scopes — it does NOT trigger the ASGI
lifespan (startup/shutdown events). We therefore initialize the connection pool,
Redis client, status_codes dict, and current_season explicitly in the `client`
fixture, mirroring exactly what the lifespan does in production.

Cleanup mirrors the lifespan shutdown in reverse.

Requires:
  - Postgres running and bootstrapped (make up && make bootstrap)
  - Redis running
  - Env vars: POSTGRES_HOST, POSTGRES_USER, POSTGRES_PASSWORD,
               POSTGRES_DB, REDIS_URL
"""

from __future__ import annotations

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app import cache, db
from app.reference import status_codes as sc


@pytest_asyncio.fixture
async def client():
    from app.main import app

    await db.init_pool()
    await cache.init_redis()
    await sc.load_status_codes(db._pool)

    async with db._pool.acquire() as conn:
        row = await conn.fetchrow("SELECT MAX(season) AS s FROM stats.seasons")
        db.current_season = row["s"]

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c

    await cache.close_redis()
    await db.close_pool()
    db.current_season = None


@pytest_asyncio.fixture(autouse=True)
async def clear_cache(client):
    """Flush Redis before each test. Depends on `client` so init has run."""
    await cache._redis.flushdb()
