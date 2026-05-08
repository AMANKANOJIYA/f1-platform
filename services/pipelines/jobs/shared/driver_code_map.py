"""
Anti-corruption layer: FastF1 3-letter driver codes → our natural-key driver_ids.

FastF1 uses codes ('HAM', 'VER'). Our DB uses natural keys ('hamilton',
'max_verstappen'). This module bridges them at the ingest boundary, exactly
like bootstrap_kaggle.py translates Ergast integer IDs to natural keys.

Load once at startup; reload only on explicit call (rare — only when new
drivers join mid-season and stats.drivers gets a new row).
"""

from __future__ import annotations

import asyncpg
from loguru import logger

_code_map: dict[str, str] = {}  # 'HAM' → 'hamilton'


async def load(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT code, driver_id FROM stats.drivers WHERE code IS NOT NULL"
        )
    _code_map.clear()
    _code_map.update({row["code"]: row["driver_id"] for row in rows})
    logger.info(f"driver_code_map loaded {len(_code_map)} entries")


def get(code: str) -> str | None:
    """Return driver_id for a 3-letter code, or None if not found."""
    return _code_map.get(code)


def all_codes() -> dict[str, str]:
    return dict(_code_map)
