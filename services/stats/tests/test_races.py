"""
Tests for /races/{season} and /races/{race_id}/results endpoints.
5 tests: happy, empty-season, 422 for season list; happy, 404 for race results.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def test_get_races_2008_happy(client: AsyncClient):
    resp = await client.get("/races/2008")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) > 0
    # Must be sorted by round
    rounds = [r["round"] for r in data]
    assert rounds == sorted(rounds)
    # Every entry has required fields
    for r in data:
        assert "race_id" in r and "name" in r and "circuit_name" in r


async def test_get_races_unknown_season_returns_empty_not_404(client: AsyncClient):
    resp = await client.get("/races/1900")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_get_races_non_integer_season_422(client: AsyncClient):
    resp = await client.get("/races/abc")
    assert resp.status_code == 422


async def test_get_race_2008_british_gp_results_happy(client: AsyncClient):
    # Canonical spot-check: Hamilton won the 2008 British GP (race_id='2008_09')
    resp = await client.get("/races/2008_09/results")
    assert resp.status_code == 200
    data = resp.json()
    assert data["race_id"] == "2008_09"
    assert data["season"] == 2008
    assert len(data["results"]) > 0
    # Winner is position_order=1; results are sorted by position_order
    winner = data["results"][0]
    assert winner["driver_id"] == "hamilton"
    assert winner["position"] == 1


async def test_get_race_results_status_text_populated(client: AsyncClient):
    resp = await client.get("/races/2008_09/results")
    assert resp.status_code == 200
    for r in resp.json()["results"]:
        assert r["status_text"]  # non-empty, from in-memory dict


async def test_get_race_results_not_found_404(client: AsyncClient):
    resp = await client.get("/races/9999_99/results")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()
