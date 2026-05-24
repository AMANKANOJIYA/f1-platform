"""
Integration test fixtures for the Pipelines Service.

Same pattern as services/stats/tests/conftest.py:
  - httpx.ASGITransport does NOT trigger ASGI lifespan events.
  - We therefore initialize the pool and driver_code_map manually.
  - Function-scoped everywhere (avoids pytest-asyncio cross-scope event loop bug).

Requires:
  - Postgres running and bootstrapped + migration applied (make up && make bootstrap
    && make alembic-upgrade)
  - Env vars: POSTGRES_HOST, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB,
               FASTF1_CACHE_DIR
"""

from __future__ import annotations

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app import db
from app.scheduler import JOB_REGISTRY, scheduler
from jobs.shared import driver_code_map, fastf1_client, minio_client
from app import config


@pytest_asyncio.fixture
async def client():
    from app.main import app

    await db.init_pool()
    fastf1_client.enable_cache(config.FASTF1_CACHE_DIR)
    await driver_code_map.load(db._pool)
    minio_client.init_minio()

    # Start scheduler so APScheduler state is available (next_run_at etc.)
    if not scheduler.running:
        scheduler.start()

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c

    if scheduler.running:
        scheduler.shutdown(wait=False)
    minio_client.close_minio()
    await db.close_pool()


@pytest_asyncio.fixture
async def pool():
    """Raw pool fixture for direct DB access in ingestion tests."""
    await db.init_pool()
    fastf1_client.enable_cache(config.FASTF1_CACHE_DIR)
    await driver_code_map.load(db._pool)
    minio_client.init_minio()
    yield db._pool
    minio_client.close_minio()
    await db.close_pool()
