"""
Tests for GET /races/{race_id}/replay-data.

Seeding approach: synthetic data inserted via db._pool for the 2018_02 anchor
race (FK constraints satisfied by bootstrapped data).  For lap-data and gap
tests we use 2024_22 (Las Vegas GP) which has real ingested position_samples,
circuit_layouts, and lap_times — no seeding required.

Race 2018_02 has no lap_times (pre-M2 era) so laps=[] is expected there.
"""

from __future__ import annotations

import json

import pytest
from httpx import AsyncClient

from app import cache, db

RACE_ID = "2018_02"
RACE_2024_22 = "2024_22"


async def _get_test_fixtures(pool) -> tuple[str, list[str]]:
    """Return (circuit_id, [driver_ids]) for the test race, plus the race winner."""
    async with pool.acquire() as conn:
        race_row = await conn.fetchrow(
            "SELECT circuit_id FROM stats.races WHERE race_id = $1", RACE_ID
        )
        result_rows = await conn.fetch(
            "SELECT DISTINCT driver_id FROM stats.results WHERE race_id = $1 LIMIT 3",
            RACE_ID,
        )
        winner_row = await conn.fetchrow(
            "SELECT driver_id FROM stats.results WHERE race_id = $1 AND position = 1",
            RACE_ID,
        )
    driver_ids = [r["driver_id"] for r in result_rows]
    # Ensure the race winner is in the seeded drivers so start_finish derivation
    # finds position samples for them.
    if winner_row and winner_row["driver_id"] not in driver_ids:
        driver_ids.append(winner_row["driver_id"])
    return race_row["circuit_id"], driver_ids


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

        # Seed position samples: 10 samples per driver (non-zero, status=OnTrack)
        samples = []
        for driver_id in driver_ids:
            for i in range(10):
                samples.append((
                    RACE_ID,
                    driver_id,
                    i * 250,      # sample_at_ms
                    100 + i * 5,  # x_dm — non-zero so start_finish derivation works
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
    """Happy path: race with ingested positions returns valid columnar JSON with all fields."""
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

    # start_finish — derived from seeded non-zero OnTrack samples
    assert "start_finish" in data
    sf = data["start_finish"]
    assert sf is not None
    assert "x_dm" in sf and "y_dm" in sf
    assert "heading_dx" in sf and "heading_dy" in sf
    # Heading must be a unit vector (length ≈ 1.0)
    import math
    length = math.hypot(sf["heading_dx"], sf["heading_dy"])
    assert abs(length - 1.0) < 0.001

    # Drivers — columnar samples + result + lap fields
    assert "drivers" in data
    assert len(data["drivers"]) >= len(driver_ids) - 1  # -1 in case of seeded extras

    for driver in data["drivers"]:
        assert "driver_id" in driver

        # Columnar samples
        assert "samples" in driver
        s = driver["samples"]
        assert "x" in s and "y" in s and "status" in s
        assert len(s["x"]) == len(s["y"]) == len(s["status"])

        # Result fields present (values may be None for some races/drivers)
        assert "grid_position" in driver
        assert "final_position" in driver
        assert "final_status" in driver
        assert isinstance(driver["final_status"], str)
        assert "final_points" in driver
        assert isinstance(driver["final_points"], (int, float))
        assert "fastest_lap_rank" in driver

        # Lap data — empty list for 2018_02 (pre-M2; no lap_times ingested)
        assert "laps" in driver
        assert isinstance(driver["laps"], list)


@pytest.mark.asyncio
async def test_replay_404_for_race_without_ingested_positions(client: AsyncClient):
    """Race exists in DB but has no circuit_layout → 404 with descriptive detail."""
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

    cache_key = f"stats:race:{RACE_ID}:replay-data:v2"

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


@pytest.mark.asyncio
async def test_lap_data_compound_matches_db(client: AsyncClient):
    """
    For 2024_22 (Las Vegas GP), Verstappen's lap 1 compound in the response
    must match what is stored in stats.lap_times.

    Requires real ingested data: circuit_layouts, position_samples, lap_times
    all populated for 2024_22.  Skipped automatically if data is absent.
    """
    async with db._pool.acquire() as conn:
        # Check pre-conditions: circuit layout and lap_times must exist
        layout_row = await conn.fetchrow(
            """
            SELECT 1 FROM stats.circuit_layouts cl
            JOIN stats.races r ON r.circuit_id = cl.circuit_id
            WHERE r.race_id = $1
            """,
            RACE_2024_22,
        )
        lap_row = await conn.fetchrow(
            """
            SELECT compound FROM stats.lap_times
            WHERE race_id = $1 AND driver_id = 'max_verstappen' AND lap = 1
            """,
            RACE_2024_22,
        )

    if layout_row is None or lap_row is None:
        pytest.skip(f"Real ingested data for {RACE_2024_22} not available in test DB")

    expected_compound = lap_row["compound"]

    resp = await client.get(f"/races/{RACE_2024_22}/replay-data")
    assert resp.status_code == 200

    data = resp.json()
    verstappen = next(
        (d for d in data["drivers"] if d["driver_id"] == "max_verstappen"),
        None,
    )
    assert verstappen is not None, "max_verstappen not found in drivers"
    assert len(verstappen["laps"]) > 0, "No laps returned for max_verstappen"
    assert verstappen["laps"][0]["lap_number"] == 1
    assert verstappen["laps"][0]["compound"] == expected_compound


@pytest.mark.asyncio
async def test_gap_to_leader_lap1(client: AsyncClient):
    """
    For 2024_22 (Las Vegas GP):
      - The race winner's lap 1 gap_to_leader_at_end_ms must be 0.
      - All other drivers who completed lap 1 must have gap >= 0.

    The leader has MIN cumulative time at lap 1, so their gap = 0 by
    construction of the window-function query.
    """
    async with db._pool.acquire() as conn:
        layout_row = await conn.fetchrow(
            """
            SELECT 1 FROM stats.circuit_layouts cl
            JOIN stats.races r ON r.circuit_id = cl.circuit_id
            WHERE r.race_id = $1
            """,
            RACE_2024_22,
        )
        lap_count = await conn.fetchval(
            "SELECT COUNT(*) FROM stats.lap_times WHERE race_id = $1",
            RACE_2024_22,
        )

    if layout_row is None or not lap_count:
        pytest.skip(f"Real ingested data for {RACE_2024_22} not available in test DB")

    resp = await client.get(f"/races/{RACE_2024_22}/replay-data")
    assert resp.status_code == 200

    data = resp.json()

    # Collect lap-1 gaps across all drivers
    lap1_gaps: dict[str, int | None] = {}
    for driver in data["drivers"]:
        if driver["laps"]:
            first_lap = driver["laps"][0]
            if first_lap["lap_number"] == 1:
                lap1_gaps[driver["driver_id"]] = first_lap["gap_to_leader_at_end_ms"]

    assert len(lap1_gaps) > 1, "Expected multiple drivers with lap 1 data"

    # Exactly one driver should have gap == 0 (the lap-1 leader)
    zero_gap_drivers = [d for d, g in lap1_gaps.items() if g == 0]
    assert len(zero_gap_drivers) == 1, (
        f"Expected exactly 1 driver with gap=0 on lap 1, got: {zero_gap_drivers}"
    )

    # All other drivers must have gap >= 0 (positive or zero)
    for driver_id, gap in lap1_gaps.items():
        assert gap is not None
        assert gap >= 0, f"Negative gap for {driver_id}: {gap}"


@pytest.mark.asyncio
async def test_replay_null_start_finish_when_no_valid_samples(client: AsyncClient):
    """
    Race with all-zero position samples returns start_finish: null without crashing.
    """
    circuit_id, driver_ids = await _get_test_fixtures(db._pool)

    async with db._pool.acquire() as conn:
        # Seed circuit layout (required for endpoint to not 404)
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

        # Delete any existing position samples for this race
        await conn.execute(
            "DELETE FROM stats.position_samples WHERE race_id = $1", RACE_ID
        )

        # Seed position samples where ALL are (0, 0) — no valid GPS data
        samples = []
        for driver_id in driver_ids:
            for i in range(10):
                samples.append((RACE_ID, driver_id, i * 250, 0, 0, 0))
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

    # Clear cache so the endpoint re-computes
    cache_key = f"stats:race:{RACE_ID}:replay-data:v2"
    await cache._redis.delete(cache_key)

    resp = await client.get(f"/races/{RACE_ID}/replay-data")
    assert resp.status_code == 200

    data = resp.json()
    assert data["start_finish"] is None, (
        f"Expected start_finish=null with all-zero samples, got {data['start_finish']}"
    )
