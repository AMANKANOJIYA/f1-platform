"""
Integration test fixtures for Predict Service.

httpx.ASGITransport does NOT trigger ASGI lifespan events. We initialize
the pool and Redis manually, mirroring stats service test pattern.
MinIO is not initialized — tests run without it; health endpoint handles
the None client gracefully.
"""

from __future__ import annotations

from io import BytesIO

import joblib
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app import cache, db, minio_client


class _StubLoader:
    def __init__(self):
        self._models = {}
        self._versions = {}

    def get_model(self, name):
        return self._models.get(name)

    def get_current_versions(self):
        return dict(self._versions)


@pytest_asyncio.fixture
async def client():
    from app.main import app

    await db.init_pool()
    await cache.init_redis()

    app.state.model_loader = _StubLoader()

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c

    await cache.close_redis()
    await db.close_pool()


@pytest_asyncio.fixture
async def client_with_models():
    from app.main import app

    await db.init_pool()
    await cache.init_redis()
    minio_client.init_minio()

    loader = _StubLoader()

    async with db._pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT model_name, version, artifact_path
               FROM predict.model_metadata WHERE is_active = TRUE"""
        )

    for row in rows:
        data = await minio_client.download_bytes(row["artifact_path"])
        model = joblib.load(BytesIO(data))
        loader._models[row["model_name"]] = model
        loader._versions[row["model_name"]] = row["version"]

    app.state.model_loader = loader

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c

    minio_client.close_minio()
    await cache.close_redis()
    await db.close_pool()


@pytest_asyncio.fixture(autouse=True)
async def clear_cache():
    await db.init_pool()
    await cache.init_redis()
    if cache._redis:
        await cache._redis.flushdb()
