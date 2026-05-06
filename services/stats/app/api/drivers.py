from __future__ import annotations

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query

from .. import config, db
from ..cache import cached_or_compute
from ..models.driver import DriverDetail, DriversListResponse, DriverResultsResponse
from ..reference.status_codes import get_status_text

router = APIRouter(tags=["drivers"])


# ---------------------------------------------------------------------------
# Cache key helpers — params sorted alphabetically per spec
# ---------------------------------------------------------------------------

def _list_key(limit: int, nationality: str | None, offset: int, q: str | None) -> str:
    return (
        f"stats:driver:list"
        f":limit={limit}"
        f":nationality={nationality or ''}"
        f":offset={offset}"
        f":q={q or ''}"
    )


def _profile_key(driver_id: str) -> str:
    return f"stats:driver:{driver_id}:profile"


def _results_cache_key(driver_id: str, season: int | None) -> str:
    return f"stats:driver:{driver_id}:results:season={season or 'all'}"


def _ttl(season: int | None) -> int:
    if season is None or db.current_season is None:
        return config.TTL_CURRENT
    return config.TTL_CURRENT if season == db.current_season else config.TTL_PAST


# ---------------------------------------------------------------------------
# GET /drivers
# ---------------------------------------------------------------------------

@router.get("/drivers", response_model=DriversListResponse)
async def list_drivers(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    nationality: str | None = Query(default=None),
    q: str | None = Query(default=None),
    conn: asyncpg.Connection = Depends(db.get_db),
) -> DriversListResponse:
    key = _list_key(limit, nationality, offset, q)

    async def compute() -> dict:
        rows = await conn.fetch(
            """
            SELECT driver_id, forename, surname, nationality,
                   code, permanent_number, url
            FROM stats.drivers
            WHERE ($1::text IS NULL OR nationality = $1)
              AND ($2::text IS NULL OR (
                    surname  ILIKE '%' || $2 || '%'
                 OR forename ILIKE '%' || $2 || '%'
              ))
            ORDER BY surname, forename
            LIMIT $3 OFFSET $4
            """,
            nationality, q, limit, offset,
        )
        total = await conn.fetchval(
            """
            SELECT COUNT(*) FROM stats.drivers
            WHERE ($1::text IS NULL OR nationality = $1)
              AND ($2::text IS NULL OR (
                    surname  ILIKE '%' || $2 || '%'
                 OR forename ILIKE '%' || $2 || '%'
              ))
            """,
            nationality, q,
        )
        return {
            "items": [dict(r) for r in rows],
            "limit": limit,
            "offset": offset,
            "total": total,
        }

    return await cached_or_compute(key, config.TTL_CURRENT, compute)


# ---------------------------------------------------------------------------
# GET /drivers/{driver_id}
# ---------------------------------------------------------------------------

@router.get("/drivers/{driver_id}", response_model=DriverDetail)
async def get_driver(
    driver_id: str,
    conn: asyncpg.Connection = Depends(db.get_db),
) -> DriverDetail:
    key = _profile_key(driver_id)

    async def compute() -> dict | None:
        row = await conn.fetchrow(
            """
            SELECT driver_id, forename, surname, dob,
                   nationality, code, permanent_number, url
            FROM stats.drivers
            WHERE driver_id = $1
            """,
            driver_id,
        )
        return dict(row) if row else None

    data = await cached_or_compute(key, config.TTL_CURRENT, compute)
    if data is None:
        raise HTTPException(status_code=404, detail=f"Driver '{driver_id}' not found")
    return data


# ---------------------------------------------------------------------------
# GET /drivers/{driver_id}/results
# ---------------------------------------------------------------------------

@router.get("/drivers/{driver_id}/results", response_model=DriverResultsResponse)
async def get_driver_results(
    driver_id: str,
    season: int | None = Query(default=None),
    conn: asyncpg.Connection = Depends(db.get_db),
) -> DriverResultsResponse:
    key = _results_cache_key(driver_id, season)
    ttl = _ttl(season)

    async def compute() -> dict | None:
        exists = await conn.fetchval(
            "SELECT 1 FROM stats.drivers WHERE driver_id = $1",
            driver_id,
        )
        if not exists:
            return None

        rows = await conn.fetch(
            """
            SELECT
                res.race_id,
                ra.season,
                ra.round,
                ra.name          AS race_name,
                ra.race_date,
                ra.circuit_id,
                c.name           AS circuit_name,
                res.team_id,
                t.name           AS team_name,
                res.grid,
                res.position,
                res.position_text,
                res.laps_completed,
                res.points::float AS points,
                res.status_id,
                res.fastest_lap_time_text,
                res.fastest_lap_time_ms
            FROM stats.results res
            JOIN stats.races    ra ON ra.race_id    = res.race_id
            JOIN stats.circuits c  ON c.circuit_id  = ra.circuit_id
            JOIN stats.teams    t  ON t.team_id     = res.team_id
            WHERE res.driver_id = $1
              AND ($2::integer IS NULL OR ra.season = $2)
            ORDER BY ra.race_date, ra.round
            """,
            driver_id, season,
        )

        results = []
        for r in rows:
            row = dict(r)
            row["status_text"] = get_status_text(row.pop("status_id"))
            results.append(row)

        return {"driver_id": driver_id, "results": results}

    data = await cached_or_compute(key, ttl, compute)
    if data is None:
        raise HTTPException(status_code=404, detail=f"Driver '{driver_id}' not found")
    return data
