"""
Read/write pipelines.data_source_state — tracks the last successfully
ingested race per data source. Used to skip already-ingested races.
"""

from __future__ import annotations

import time

import asyncpg


async def get_watermark(conn: asyncpg.Connection, source: str) -> str | None:
    """Return last_ingested_race_id for source, or None if never ingested."""
    row = await conn.fetchrow(
        "SELECT last_ingested_race_id FROM pipelines.data_source_state WHERE source = $1",
        source,
    )
    return row["last_ingested_race_id"] if row else None


async def set_watermark(conn: asyncpg.Connection, source: str, race_id: str) -> None:
    """Upsert the watermark for source to race_id."""
    await conn.execute(
        """
        INSERT INTO pipelines.data_source_state
            (source, last_ingested_race_id, last_ingested_at_ms)
        VALUES ($1, $2, $3)
        ON CONFLICT (source) DO UPDATE SET
            last_ingested_race_id = EXCLUDED.last_ingested_race_id,
            last_ingested_at_ms   = EXCLUDED.last_ingested_at_ms
        """,
        source,
        race_id,
        int(time.time() * 1000),
    )
