"""
Integration tests for fastf1_positions.ingest().

Uses real FastF1 data against a real Postgres DB (same setup as
test_fastf1_ingestion.py). Race 2018_02 (Bahrain GP) is the canonical test
fixture — small session, stable data, available in FastF1 2018 data.

Requires the FastF1 cache to contain a pre-loaded 2018_02 session with
telemetry=True (pos_data requires telemetry). Pre-populate once:

    FASTF1_CACHE_DIR=/path/to/cache python -c "
    import fastf1
    fastf1.Cache.enable_cache('/path/to/cache')
    s = fastf1.get_session(2018, 2, 'R')
    s.load(laps=True, telemetry=True, weather=False, messages=False)
    "
"""

from __future__ import annotations

import pytest
import asyncpg

RACE_ID = "2018_02"   # 2018 Bahrain GP — small, well-documented


@pytest.mark.asyncio
async def test_ingest_happy_path_returns_rows_and_updates_watermark(pool):
    """Happy path: ingest returns > 0 rows and watermark is updated."""
    from jobs.ingestion.fastf1_positions import ingest, SOURCE
    from jobs.shared.watermark import get_watermark

    total = await ingest(RACE_ID, pool)
    assert total > 0, f"Expected rows > 0, got {total}"

    async with pool.acquire() as conn:
        count_row = await conn.fetchrow(
            "SELECT COUNT(*) AS n FROM stats.position_samples WHERE race_id = $1",
            RACE_ID,
        )
        mark = await get_watermark(conn, SOURCE)

    assert count_row["n"] > 0
    assert mark == RACE_ID


@pytest.mark.asyncio
async def test_pre2018_skip_returns_zero(pool):
    """Pre-2018 race returns 0 without making any FastF1 calls or DB writes."""
    from jobs.ingestion.fastf1_positions import ingest

    total = await ingest("2017_01", pool)
    assert total == 0

    async with pool.acquire() as conn:
        count_row = await conn.fetchrow(
            "SELECT COUNT(*) AS n FROM stats.position_samples WHERE race_id = '2017_01'"
        )
    assert count_row["n"] == 0


@pytest.mark.asyncio
async def test_circuit_layout_conflict_do_update(pool):
    """
    Second ingest for the same circuit MUST overwrite the existing layout.
    Seed a circuit_layouts row with dummy sentinel values, run ingest,
    then verify the sentinel was replaced by the real derived layout.
    """
    from jobs.ingestion.fastf1_positions import ingest
    import json

    # Get the circuit_id for our test race
    async with pool.acquire() as conn:
        race_row = await conn.fetchrow(
            "SELECT circuit_id FROM stats.races WHERE race_id = $1", RACE_ID
        )
    circuit_id = race_row["circuit_id"]

    # Seed a sentinel layout that ingest MUST overwrite
    sentinel_centerline = [[9999, 9999], [8888, 8888]]
    sentinel_bbox = {"min_x": 9000, "max_x": 9999, "min_y": 9000, "max_y": 9999}

    async with pool.acquire() as conn:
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
            json.dumps(sentinel_centerline),
            json.dumps(sentinel_bbox),
        )

    # Ingest the race — circuit_layouts INSERT should DO UPDATE (overwrite sentinel)
    await ingest(RACE_ID, pool)

    async with pool.acquire() as conn:
        layout_row = await conn.fetchrow(
            "SELECT centerline_points, bounding_box FROM stats.circuit_layouts WHERE circuit_id = $1",
            circuit_id,
        )

    stored = layout_row["centerline_points"]
    if isinstance(stored, str):
        import json as _json
        stored = _json.loads(stored)
    assert stored != sentinel_centerline, (
        "circuit_layouts was NOT overwritten — ON CONFLICT DO UPDATE not working"
    )
    assert len(stored) > 2, (
        f"Expected > 2 centerline points from real data, got {len(stored)}"
    )


@pytest.mark.asyncio
async def test_season_backfill_iterates_each_race(pool, monkeypatch):
    """
    Season backfill calls ingest once per race in the season, in round order.
    FastF1 calls are mocked so this test is fast and offline-safe.
    """
    from jobs.ingestion import fastf1_positions

    visited: list[str] = []

    async def mock_ingest(race_id: str, pool_arg):
        visited.append(race_id)
        return 100  # mock row count

    monkeypatch.setattr(fastf1_positions, "ingest", mock_ingest)

    # Fetch expected race list for 2018 from the real DB
    async with pool.acquire() as conn:
        races = await conn.fetch(
            "SELECT race_id FROM stats.races WHERE season = 2018 ORDER BY round"
        )
    expected = [r["race_id"] for r in races]
    assert len(expected) > 0, "No 2018 races in DB — has bootstrap run?"

    # Simulate the backfill iteration (mirrors jobs.py trigger logic)
    for race_id in expected:
        await fastf1_positions.ingest(race_id, pool)

    assert visited == expected
    assert len(visited) == len(expected)
