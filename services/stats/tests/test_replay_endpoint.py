"""
Tests for GET /races/{race_id}/replay-data.

Seeding approach: we insert synthetic position_samples and circuit_layouts
rows directly via db._pool rather than running a full positions ingest.
This keeps tests fast and self-contained.

Race 2018_02 (Bahrain GP) is used as the anchor — it exists in the bootstrapped
DB so race/driver/team FK constraints are satisfied.
"""

from __future__ import annotations

import json

import pytest
from httpx import AsyncClient

from app import cache, db

RACE_ID = "2018_02"


async def _get_test_fixtures(pool) -> tuple[str, list[str]]:
    """Return (circuit_id, [driver_ids]) for the test race."""
    async with pool.acquire() as conn:
        race_row = await conn.fetchrow(
            "SELECT circuit_id FROM stats.races WHERE race_id = $1", RACE_ID
        )
        result_rows = await conn.fetch(
            "SELECT DISTINCT driver_id FROM stats.results WHERE race_id = $1 LIMIT 3",
            RACE_ID,
        )
    return race_row["circuit_id"], [r["driver_id"] for r in result_rows]


async def _seed_replay_data(pool, circuit_id: str, driver_ids: list[str]) -> None:
    """Seed minimal position_samples + circuit_layouts for the test race."""
    async with pool.acquire() as conn:
        # Seed circuit layout
        await conn.execute(
            """
            INSERT INTO stats.circuit_layouts
                (circuit_id, race_id_source, centerline_points, bounding_box)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (circuit_id) DO UPDATE SET
                centerline_points = EXCLUDED.centerline_points,
                bounding_box      = EXCLUDED.bounding_box
            """,
            circuit_id,
            RACE_ID,
            json.dumps([[100, 200], [300, 400], [500, 600]]),
            json.dumps({"min_x": 100, "max_x": 500, "min_y": 200, "max_y": 600}),
        )

        # Seed position samples: 10 samples per driver
        samples = []
        for driver_id in driver_ids:
            for i in range(10):
                samples.append((
                    RACE_ID,
                    driver_id,
                    i * 250,      # sample_at_ms
                    100 + i * 5,  # x_dm
                    200 + i * 5,  # y_dm
                    0,            # status: OnTrack
                ))
        await conn.executemany(
            """
            INSERT INTO stats.position_samples
                (race_id, driver_id, sample_at_ms, x_dm, y_dm, status)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (race_id, driver_id, sample_at_ms) DO UPDATE SET
                x_dm = EXCLUDED.x_dm, y_dm = EXCLUDED.y_dm, status = EXCLUDED.status
            """,
            samples,
        )


@pytest.mark.asyncio
async def test_replay_happy_path_returns_valid_columnar_json(client: AsyncClient):
    """Happy path: race with ingested positions returns valid columnar JSON."""
    circuit_id, driver_ids = await _get_test_fixtures(db._pool)
    await _seed_replay_data(db._pool, circuit_id, driver_ids)

    resp = await client.get(f"/races/{RACE_ID}/replay-data")
    assert resp.status_code == 200

    data = resp.json()

    # Top-level fields
    assert data["race_id"] == RACE_ID
    assert isinstance(data["race_name"], str) and data["race_name"]
    assert isinstance(data["circuit_id"], str)
    assert data["sample_interval_ms"] == 250
    assert data["duration_ms"] >= 0

    # Track layout
    assert "track" in data
    assert isinstance(data["track"]["centerline"], list)
    assert len(data["track"]["centerline"]) >= 2
    assert isinstance(data["track"]["bounding_box"], dict)
    assert {"min_x", "max_x", "min_y", "max_y"} <= data["track"]["bounding_box"].keys()

    # Drivers — columnar samples
    assert "drivers" in data
    assert len(data["drivers"]) >= len(driver_ids)

    for driver in data["drivers"]:
        assert "driver_id" in driver
        assert "samples" in driver
        samples = driver["samples"]
        assert "x" in samples and "y" in samples and "status" in samples
        assert isinstance(samples["x"], list)
        assert isinstance(samples["y"], list)
        assert isinstance(samples["status"], list)
        assert len(samples["x"]) == len(samples["y"]) == len(samples["status"])


@pytest.mark.asyncio
async def test_replay_404_for_race_without_ingested_positions(client: AsyncClient):
    """Race exists in DB but has no circuit_layout → 404 with descriptive detail."""
    # Use a race that exists but whose circuit_layout we ensure is absent
    async with db._pool.acquire() as conn:
        # Pick a race from 2008 (pre-FastF1 era — unlikely to have layout)
        race_row = await conn.fetchrow(
            "SELECT race_id, circuit_id FROM stats.races WHERE season = 2008 LIMIT 1"
        )
        # Remove any existing layout for this circuit to guarantee clean state
        await conn.execute(
            "DELETE FROM stats.circuit_layouts WHERE circuit_id = $1",
            race_row["circuit_id"],
        )

    resp = await client.get(f"/races/{race_row['race_id']}/replay-data")
    assert resp.status_code == 404
    assert "not yet ingested" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_replay_404_for_unknown_race(client: AsyncClient):
    """Completely unknown race_id → 404 with 'not found' detail."""
    resp = await client.get("/races/9999_99/replay-data")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_replay_cache_hit_on_second_call(client: AsyncClient):
    """
    Second call for the same race hits the Redis cache.
    Verified by checking the Redis key exists after the first call and that
    both calls return identical responses.
    """
    circuit_id, driver_ids = await _get_test_fixtures(db._pool)
    await _seed_replay_data(db._pool, circuit_id, driver_ids)

    cache_key = f"stats:race:{RACE_ID}:replay-data"

    # First call — cache miss, populates Redis
    resp1 = await client.get(f"/races/{RACE_ID}/replay-data")
    assert resp1.status_code == 200

    # Redis must now hold the key
    raw = await cache._redis.get(cache_key)
    assert raw is not None, "Cache not populated after first call"

    # Second call — cache hit, same response
    resp2 = await client.get(f"/races/{RACE_ID}/replay-data")
    assert resp2.status_code == 200
    assert resp1.json() == resp2.json()
