"""
API tests for GET /runs and GET /runs/{run_id}.
"""

from __future__ import annotations

import time
import uuid

import asyncpg
import pytest
import pytest_asyncio
from httpx import AsyncClient


async def _insert_run(pool: asyncpg.Pool, status: str = "success", source: str = "test_src") -> str:
    run_id = f"test_{uuid.uuid4().hex[:8]}"
    ms = int(time.time() * 1000)
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO pipelines.ingestion_runs
                (run_id, source, status, started_at_ms, finished_at_ms, rows_loaded)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT DO NOTHING
            """,
            run_id, source, status, ms, ms + 1000, 42,
        )
    return run_id


# ---------------------------------------------------------------------------
# GET /runs
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_runs_returns_page(client: AsyncClient, pool):
    await _insert_run(pool)
    resp = await client.get("/runs")
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data
    assert isinstance(data["items"], list)


@pytest.mark.asyncio
async def test_list_runs_filter_by_status(client: AsyncClient, pool):
    await _insert_run(pool, status="success", source="filter_test_src")
    await _insert_run(pool, status="failed", source="filter_test_src")

    resp = await client.get("/runs?status=success&source=filter_test_src")
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert all(i["status"] == "success" for i in items)


@pytest.mark.asyncio
async def test_list_runs_invalid_status_returns_422(client: AsyncClient):
    resp = await client.get("/runs?status=banana")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_list_runs_limit_respected(client: AsyncClient, pool):
    for _ in range(5):
        await _insert_run(pool)
    resp = await client.get("/runs?limit=2")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) <= 2
    assert data["limit"] == 2


@pytest.mark.asyncio
async def test_list_runs_limit_max_100(client: AsyncClient):
    resp = await client.get("/runs?limit=200")
    assert resp.status_code == 422   # FastAPI enforces le=100


# ---------------------------------------------------------------------------
# GET /runs/{run_id}
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_run_found(client: AsyncClient, pool):
    run_id = await _insert_run(pool)
    resp = await client.get(f"/runs/{run_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["run_id"] == run_id
    assert data["rows_loaded"] == 42


@pytest.mark.asyncio
async def test_get_run_not_found(client: AsyncClient):
    resp = await client.get("/runs/definitely_does_not_exist_xyz")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_get_run_shape(client: AsyncClient, pool):
    run_id = await _insert_run(pool, status="failed")
    resp = await client.get(f"/runs/{run_id}")
    data = resp.json()
    assert set(data.keys()) >= {
        "run_id", "source", "status", "started_at_ms",
        "finished_at_ms", "rows_loaded", "error_message",
    }
