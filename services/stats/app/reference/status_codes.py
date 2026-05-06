from __future__ import annotations

import asyncpg

# Populated once at startup. Routes call get_status_text() — O(1) dict lookup,
# no per-request DB join. ~140 entries; never changes between ingestion runs.
_status_map: dict[int, str] = {}


async def load_status_codes(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT status_id, status_text FROM stats.status_codes"
        )
    _status_map.update({row["status_id"]: row["status_text"] for row in rows})


def get_status_text(status_id: int) -> str:
    return _status_map.get(status_id, "Unknown")
