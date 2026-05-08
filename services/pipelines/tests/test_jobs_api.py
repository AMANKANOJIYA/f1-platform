"""
API tests for GET /jobs, GET /jobs/{id}, POST /jobs/{id}/trigger.

Happy / 404 / 422 cases for each endpoint.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_list_jobs_returns_all_three(client: AsyncClient):
    resp = await client.get("/jobs")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    ids = {j["job_id"] for j in data}
    assert ids == {
        "weekly_kaggle_refresh",
        "post_race_fastf1_ingestion",
        "backfill_fastf1_historical",
    }


@pytest.mark.asyncio
async def test_list_jobs_shape(client: AsyncClient):
    resp = await client.get("/jobs")
    job = next(j for j in resp.json() if j["job_id"] == "weekly_kaggle_refresh")
    assert job["name"] == "Weekly Kaggle Refresh"
    assert "cron" in job["schedule"]
    assert "next_run_at" in job          # may be None if scheduler not running
    assert "last_run_status" in job


@pytest.mark.asyncio
async def test_list_jobs_backfill_has_null_schedule(client: AsyncClient):
    resp = await client.get("/jobs")
    backfill = next(j for j in resp.json() if j["job_id"] == "backfill_fastf1_historical")
    assert backfill["schedule"] is None


# ---------------------------------------------------------------------------
# GET /jobs/{job_id}
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_known_job(client: AsyncClient):
    resp = await client.get("/jobs/weekly_kaggle_refresh")
    assert resp.status_code == 200
    data = resp.json()
    assert data["job_id"] == "weekly_kaggle_refresh"
    assert "recent_runs" in data
    assert isinstance(data["recent_runs"], list)


@pytest.mark.asyncio
async def test_get_unknown_job_returns_404(client: AsyncClient):
    resp = await client.get("/jobs/does_not_exist")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_get_job_recent_runs_limit(client: AsyncClient):
    resp = await client.get("/jobs/weekly_kaggle_refresh")
    assert len(resp.json()["recent_runs"]) <= 10


# ---------------------------------------------------------------------------
# POST /jobs/{job_id}/trigger
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_trigger_unknown_job_returns_404(client: AsyncClient):
    resp = await client.post("/jobs/no_such_job/trigger", json={"params": {}})
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_trigger_fastf1_without_race_id_returns_422(client: AsyncClient):
    resp = await client.post(
        "/jobs/post_race_fastf1_ingestion/trigger",
        json={"params": {}},
    )
    assert resp.status_code == 422
    assert "race_id" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_trigger_backfill_without_season_returns_422(client: AsyncClient):
    resp = await client.post(
        "/jobs/backfill_fastf1_historical/trigger",
        json={"params": {}},
    )
    assert resp.status_code == 422
    assert "season" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_trigger_kaggle_returns_202(client: AsyncClient):
    """
    Triggering weekly_kaggle_refresh returns 202 Accepted immediately.
    The background task runs asynchronously — we only check the response shape.
    """
    resp = await client.post("/jobs/weekly_kaggle_refresh/trigger", json={"params": {}})
    assert resp.status_code == 202
    data = resp.json()
    assert data["job_id"] == "weekly_kaggle_refresh"
    assert "run_id" in data
