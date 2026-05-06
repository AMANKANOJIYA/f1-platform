from __future__ import annotations

import asyncpg
from fastapi import APIRouter, Depends, HTTPException

from .. import config, db
from ..cache import cached_or_compute
from ..models.race import RaceDetail, RaceSummary
from ..reference.status_codes import get_status_text

router = APIRouter(tags=["races"])


# ---------------------------------------------------------------------------
# Cache key helpers
# ---------------------------------------------------------------------------

def _season_key(season: int) -> str:
    return f"stats:race:season:{season}"


def _race_results_key(race_id: str) -> str:
    return f"stats:race:{race_id}:results"


def _ttl_for_season(season: int) -> int:
    if db.current_season is None:
        return config.TTL_CURRENT
    return config.TTL_CURRENT if season == db.current_season else config.TTL_PAST


def _season_from_race_id(race_id: str) -> int:
    return int(race_id.split("_")[0])


# ---------------------------------------------------------------------------
# GET /races/{season}
# ---------------------------------------------------------------------------

@router.get("/races/{season}", response_model=list[RaceSummary])
async def list_races(
    season: int,
    conn: asyncpg.Connection = Depends(db.get_db),
) -> list[RaceSummary]:
    key = _season_key(season)
    ttl = _ttl_for_season(season)

    async def compute() -> list:
        rows = await conn.fetch(
            """
            SELECT
                r.race_id,
                r.season,
                r.round,
                r.name,
                r.race_date,
                r.circuit_id,
                c.name    AS circuit_name,
                c.country AS circuit_country
            FROM stats.races    r
            JOIN stats.circuits c ON c.circuit_id = r.circuit_id
            WHERE r.season = $1
            ORDER BY r.round
            """,
            season,
        )
        return [dict(r) for r in rows]

    # Empty list (no races for that season) is a valid 200 response, not 404.
    return await cached_or_compute(key, ttl, compute) or []


# ---------------------------------------------------------------------------
# GET /races/{race_id}/results
# ---------------------------------------------------------------------------

@router.get("/races/{race_id}/results", response_model=RaceDetail)
async def get_race_results(
    race_id: str,
    conn: asyncpg.Connection = Depends(db.get_db),
) -> RaceDetail:
    key = _race_results_key(race_id)
    ttl = _ttl_for_season(_season_from_race_id(race_id))

    async def compute() -> dict | None:
        race_row = await conn.fetchrow(
            """
            SELECT
                r.race_id,
                r.season,
                r.round,
                r.name,
                r.race_date,
                r.circuit_id,
                c.name    AS circuit_name,
                c.country AS circuit_country
            FROM stats.races    r
            JOIN stats.circuits c ON c.circuit_id = r.circuit_id
            WHERE r.race_id = $1
            """,
            race_id,
        )
        if race_row is None:
            return None

        result_rows = await conn.fetch(
            """
            SELECT
                res.driver_id,
                d.forename,
                d.surname,
                res.team_id,
                t.name           AS team_name,
                res.grid,
                res.position,
                res.position_text,
                res.position_order,
                res.laps_completed,
                res.points::float AS points,
                res.status_id,
                res.fastest_lap_time_text
            FROM stats.results res
            JOIN stats.drivers d ON d.driver_id = res.driver_id
            JOIN stats.teams   t ON t.team_id   = res.team_id
            WHERE res.race_id = $1
            ORDER BY res.position_order
            """,
            race_id,
        )

        results = []
        for r in result_rows:
            row = dict(r)
            row["status_text"] = get_status_text(row.pop("status_id"))
            results.append(row)

        race = dict(race_row)
        race["results"] = results
        return race

    data = await cached_or_compute(key, ttl, compute)
    if data is None:
        raise HTTPException(status_code=404, detail=f"Race '{race_id}' not found")
    return data
