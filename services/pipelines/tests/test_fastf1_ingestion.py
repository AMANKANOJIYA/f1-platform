"""
Integration tests for fastf1_session.ingest().

Uses real FastF1 data against a real Postgres DB.
The FastF1 cache directory (FASTF1_CACHE_DIR) should contain a pre-cached
2018 Bahrain GP session to make tests deterministic and offline-safe.

To pre-populate the cache (run once):
    FASTF1_CACHE_DIR=/path/to/cache python -c "
    import fastf1
    fastf1.Cache.enable_cache('/path/to/cache')
    s = fastf1.get_session(2018, 1, 'R')
    s.load(laps=True, weather=True, telemetry=False, messages=False)
    "

Race: 2018 Bahrain Grand Prix — round 2 (race_id '2018_02').
Small session, stable data, available from FastF1 2018 data.
"""

from __future__ import annotations

import pytest
import asyncpg


RACE_ID = "2018_02"   # 2018 Bahrain GP — small, well-documented


@pytest.mark.asyncio
async def test_ingest_returns_nonzero_rows(pool):
    from jobs.ingestion.fastf1_session import ingest

    total = await ingest(RACE_ID, pool)
    assert total > 0, "Expected rows to be inserted"


@pytest.mark.asyncio
async def test_ingest_populates_lap_times(pool):
    from jobs.ingestion.fastf1_session import ingest

    await ingest(RACE_ID, pool)

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT COUNT(*) AS n FROM stats.lap_times WHERE race_id = $1", RACE_ID
        )
    assert row["n"] > 0


@pytest.mark.asyncio
async def test_ingest_lap_times_have_compound(pool):
    from jobs.ingestion.fastf1_session import ingest

    await ingest(RACE_ID, pool)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT DISTINCT compound FROM stats.lap_times
            WHERE race_id = $1 AND compound IS NOT NULL
            """,
            RACE_ID,
        )
    compounds = {r["compound"] for r in rows}
    # 2018 Bahrain used SOFT, MEDIUM, HARD — at least one should be present
    assert len(compounds) > 0
    assert compounds <= {"SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET",
                         "ULTRASOFT", "SUPERSOFT", "HYPERSOFT", "SUPERHARD"}


@pytest.mark.asyncio
async def test_ingest_populates_weather(pool):
    from jobs.ingestion.fastf1_session import ingest

    await ingest(RACE_ID, pool)

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT COUNT(*) AS n FROM stats.weather WHERE race_id = $1", RACE_ID
        )
    assert row["n"] > 0


@pytest.mark.asyncio
async def test_ingest_idempotent(pool):
    """Re-running ingest on the same race produces identical row counts."""
    from jobs.ingestion.fastf1_session import ingest

    total1 = await ingest(RACE_ID, pool)
    total2 = await ingest(RACE_ID, pool)
    assert total1 == total2


@pytest.mark.asyncio
async def test_ingest_updates_watermark(pool):
    from jobs.ingestion.fastf1_session import ingest, SOURCE
    from jobs.shared.watermark import get_watermark

    await ingest(RACE_ID, pool)

    async with pool.acquire() as conn:
        mark = await get_watermark(conn, SOURCE)
    assert mark == RACE_ID


@pytest.mark.asyncio
async def test_ingest_pre2018_skips_with_zero(pool):
    """Pre-2018 race returns 0 rows and logs a warning, does not crash."""
    from jobs.ingestion.fastf1_session import ingest

    total = await ingest("2017_01", pool)
    assert total == 0


@pytest.mark.asyncio
async def test_ingest_unknown_race_raises(pool):
    """Unknown race_id raises ValueError."""
    from jobs.ingestion.fastf1_session import ingest

    with pytest.raises(ValueError, match="not found in stats.races"):
        await ingest("2018_99", pool)
