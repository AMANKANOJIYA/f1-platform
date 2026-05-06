"""
Tests for /drivers/{driver_id}/results endpoint + cache unit tests.
5 integration tests + cache key / TTL unit tests.
"""

from __future__ import annotations

import time

import pytest
from httpx import AsyncClient


# ---------------------------------------------------------------------------
# Integration tests — driver results endpoint
# ---------------------------------------------------------------------------

async def test_get_driver_results_hamilton_happy(client: AsyncClient):
    resp = await client.get("/drivers/hamilton/results")
    assert resp.status_code == 200
    data = resp.json()
    assert data["driver_id"] == "hamilton"
    assert len(data["results"]) > 0
    # Spot-check: Hamilton 2008 British GP = position 1
    british_2008 = [r for r in data["results"] if r["race_id"] == "2008_09"]
    assert len(british_2008) == 1
    assert british_2008[0]["position"] == 1
    assert british_2008[0]["status_text"]  # resolved from in-memory map


async def test_get_driver_results_season_filter(client: AsyncClient):
    resp = await client.get("/drivers/hamilton/results?season=2008")
    assert resp.status_code == 200
    data = resp.json()
    assert all(r["season"] == 2008 for r in data["results"])
    # Confirm the British GP is in the filtered set
    assert any(r["race_id"] == "2008_09" for r in data["results"])


async def test_get_driver_results_not_found_404(client: AsyncClient):
    resp = await client.get("/drivers/no_such_driver_xyz_abc/results")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


async def test_cache_hit_faster_than_miss(client: AsyncClient):
    t0 = time.perf_counter()
    r1 = await client.get("/drivers/hamilton")
    miss_ms = (time.perf_counter() - t0) * 1000

    t0 = time.perf_counter()
    r2 = await client.get("/drivers/hamilton")
    hit_ms = (time.perf_counter() - t0) * 1000

    assert r1.status_code == r2.status_code == 200
    assert r1.json() == r2.json()
    # Cache hit must be faster (or at worst equal — flaky guard: 10x threshold
    # is strong; we only assert hit < miss to avoid flakiness on fast hardware)
    assert hit_ms < miss_ms


async def test_cache_miss_then_hit_data_identical(client: AsyncClient):
    r1 = await client.get("/races/2008_09/results")
    r2 = await client.get("/races/2008_09/results")
    assert r1.status_code == r2.status_code == 200
    assert r1.json() == r2.json()


# ---------------------------------------------------------------------------
# Unit tests — cache key construction
# ---------------------------------------------------------------------------

async def test_driver_results_cache_key_no_season():
    from app.api.drivers import _results_cache_key

    key = _results_cache_key("hamilton", None)
    assert key == "stats:driver:hamilton:results:season=all"


async def test_driver_results_cache_key_with_season():
    from app.api.drivers import _results_cache_key

    key = _results_cache_key("hamilton", 2008)
    assert key == "stats:driver:hamilton:results:season=2008"


async def test_driver_list_cache_key_sorted():
    from app.api.drivers import _list_key

    k = _list_key(50, "British", 0, None)
    # Params are alphabetically ordered in the key: limit < nationality < offset < q
    assert k == "stats:driver:list:limit=50:nationality=British:offset=0:q="


# ---------------------------------------------------------------------------
# Unit tests — TTL logic
# ---------------------------------------------------------------------------

async def test_past_season_ttl(client: AsyncClient):
    from app import config
    from app.cache import _redis

    resp = await client.get("/races/2008")
    assert resp.status_code == 200

    ttl = await _redis.ttl("stats:race:season:2008")
    assert 0 < ttl <= config.TTL_PAST
    assert ttl > config.TTL_CURRENT  # must be the long TTL


async def test_current_season_ttl(client: AsyncClient):
    from app import config, db
    from app.cache import _redis

    current = db.current_season
    resp = await client.get(f"/races/{current}")
    assert resp.status_code == 200

    ttl = await _redis.ttl(f"stats:race:season:{current}")
    assert 0 < ttl <= config.TTL_CURRENT
