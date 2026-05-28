"""
Integration tests for prediction endpoints.

Requires: postgres with stats + pipelines data, redis, models loaded.
"""

from __future__ import annotations

import time

import pytest


@pytest.mark.asyncio
async def test_predict_nonexistent_race_returns_404(client_with_models):
    resp = await client_with_models.get("/predict/race/9999_99/full")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_predict_returns_503_without_models(client):
    resp = await client.get("/predict/race/2024_01/full")
    assert resp.status_code == 503


@pytest.mark.asyncio
async def test_predict_invalid_race_id_format(client):
    resp = await client.get("/predict/race/badformat/full")
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_predict_race_full_returns_valid_schema(client_with_models):
    resp = await client_with_models.get("/predict/race/2024_01/full")
    if resp.status_code == 404:
        pytest.skip("Race 2024_01 not in database")

    assert resp.status_code == 200
    data = resp.json()

    assert "race_id" in data
    assert "winner" in data
    assert "podium" in data
    assert "finishing_order" in data
    assert isinstance(data["finishing_order"], list)
    assert len(data["finishing_order"]) > 0
    assert data["finishing_order"][0]["position"] == 1
    assert data["finishing_order"][0]["gap_to_winner_ms"] == 0

    for entry in data["finishing_order"]:
        assert "driver_id" in entry
        assert "predicted_race_time_ms" in entry
        assert entry["predicted_race_time_ms"] > 0

    assert "laptime_model_version" in data
    assert "racetime_model_version" in data


@pytest.mark.asyncio
async def test_cache_hit_is_fast(client_with_models):
    resp1 = await client_with_models.get("/predict/race/2024_01/full")
    if resp1.status_code != 200:
        pytest.skip("Race 2024_01 not available")

    t0 = time.perf_counter()
    resp2 = await client_with_models.get("/predict/race/2024_01/full")
    cache_ms = (time.perf_counter() - t0) * 1000

    assert resp2.status_code == 200
    assert cache_ms < 50, f"Cache hit took {cache_ms:.0f}ms, expected <50ms"
    assert resp1.json() == resp2.json()


@pytest.mark.asyncio
async def test_winner_consistent_with_full(client_with_models):
    full_resp = await client_with_models.get("/predict/race/2024_01/full")
    if full_resp.status_code != 200:
        pytest.skip("Race 2024_01 not available")

    winner_resp = await client_with_models.get("/predict/race/2024_01/winner")
    assert winner_resp.status_code == 200
    assert winner_resp.json()["winner"] == full_resp.json()["winner"]


@pytest.mark.asyncio
async def test_podium_consistent_with_full(client_with_models):
    full_resp = await client_with_models.get("/predict/race/2024_01/full")
    if full_resp.status_code != 200:
        pytest.skip("Race 2024_01 not available")

    podium_resp = await client_with_models.get("/predict/race/2024_01/podium")
    assert podium_resp.status_code == 200
    assert podium_resp.json()["podium"] == full_resp.json()["podium"]


@pytest.mark.asyncio
async def test_predict_laptime_valid(client_with_models):
    resp = await client_with_models.post("/predict/laptime", json={
        "driver_id": "max_verstappen",
        "circuit_id": "silverstone",
        "compound": "MEDIUM",
        "tire_age_laps": 15,
        "lap_number": 25,
        "is_dry": True,
        "air_temp_c": 22,
        "track_temp_c": 35,
    })
    if resp.status_code == 404:
        pytest.skip("No race data for silverstone")

    assert resp.status_code == 200
    data = resp.json()
    assert "predicted_lap_time_ms" in data
    assert "baseline_ms" in data
    assert "residual_ms" in data
    assert "model_version" in data
    assert 50000 < data["predicted_lap_time_ms"] < 200000
