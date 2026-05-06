"""
Tests for /drivers and /drivers/{driver_id} endpoints.
5 tests: happy, 404, 422 for list; happy, 404 for detail.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def test_list_drivers_happy(client: AsyncClient):
    resp = await client.get("/drivers?limit=10&offset=0")
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data and "total" in data
    assert data["limit"] == 10
    assert data["offset"] == 0
    assert isinstance(data["items"], list)
    assert len(data["items"]) <= 10
    assert data["total"] > 0


async def test_list_drivers_nationality_filter(client: AsyncClient):
    resp = await client.get("/drivers?nationality=British&limit=50")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) > 0
    for item in data["items"]:
        assert item["nationality"] == "British"


async def test_list_drivers_search_q_finds_hamilton(client: AsyncClient):
    resp = await client.get("/drivers?q=hamilton")
    assert resp.status_code == 200
    data = resp.json()
    ids = [d["driver_id"] for d in data["items"]]
    assert "hamilton" in ids


async def test_list_drivers_limit_exceeds_max_422(client: AsyncClient):
    resp = await client.get("/drivers?limit=999")
    assert resp.status_code == 422


async def test_list_drivers_negative_offset_422(client: AsyncClient):
    resp = await client.get("/drivers?offset=-1")
    assert resp.status_code == 422


async def test_get_driver_hamilton_happy(client: AsyncClient):
    resp = await client.get("/drivers/hamilton")
    assert resp.status_code == 200
    data = resp.json()
    assert data["driver_id"] == "hamilton"
    assert data["surname"] == "Hamilton"
    assert data["nationality"] == "British"


async def test_get_driver_not_found_404(client: AsyncClient):
    resp = await client.get("/drivers/no_such_driver_xyz_abc")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()
