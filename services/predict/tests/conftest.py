"""
Integration test fixtures for Predict Service.

httpx.ASGITransport does NOT trigger ASGI lifespan events. We initialize
the pool and Redis manually, mirroring stats service test pattern.
MinIO is not initialized — tests run without it; health endpoint handles
the None client gracefully.
"""

from __future__ import annotations

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app import cache, db


@pytest_asyncio.fixture
async def client():
    from app.main import app

    await db.init_pool()
    await cache.init_redis()

    # Attach a minimal model_loader stub so health endpoint doesn't crash.
    class _StubLoader:
        def get_current_versions(self):
            return {}

    app.state.model_loader = _StubLoader()

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c

    await cache.close_redis()
    await db.close_pool()


@pytest_asyncio.fixture(autouse=True)
async def clear_cache(client):
    await cache._redis.flushdb()
