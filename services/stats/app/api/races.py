from __future__ import annotations

from collections import defaultdict

import asyncpg
from fastapi import APIRouter, Depends, HTTPException

from .. import config, db
from ..cache import cached_or_compute
from ..models.race import RaceDetail, RaceSummary
from ..models.replay import ReplayDataResponse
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


def _replay_key(race_id: str) -> str:
    return f"stats:race:{race_id}:replay-data"


class _MissingLayout(Exception):
    """Raised inside cached_or_compute when circuit_layouts row is absent.
    Propagates cleanly through the helper so the caller can return a distinct
    404 message without caching the miss."""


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


# ---------------------------------------------------------------------------
# GET /races/{race_id}/replay-data
# ---------------------------------------------------------------------------

@router.get("/races/{race_id}/replay-data", response_model=ReplayDataResponse)
async def get_replay_data(
    race_id: str,
    conn: asyncpg.Connection = Depends(db.get_db),
) -> ReplayDataResponse:
    key = _replay_key(race_id)
    # Historical position data is settled; 24h TTL is safe.
    ttl = config.TTL_PAST

    async def compute() -> dict | None:
        # 1. Verify race exists
        race_row = await conn.fetchrow(
            """
            SELECT r.race_id, r.name, r.circuit_id
            FROM stats.races r
            WHERE r.race_id = $1
            """,
            race_id,
        )
        if race_row is None:
            return None  # signals "race not found" — caller raises 404

        # 2. Fetch circuit layout (raises _MissingLayout if absent — not cached)
        layout_row = await conn.fetchrow(
            """
            SELECT centerline_points, bounding_box
            FROM stats.circuit_layouts
            WHERE circuit_id = $1
            """,
            race_row["circuit_id"],
        )
        if layout_row is None:
            raise _MissingLayout()

        # 3. Fetch all position samples for this race (~430k rows)
        samples = await conn.fetch(
            """
            SELECT driver_id, sample_at_ms, x_dm, y_dm, status
            FROM stats.position_samples
            WHERE race_id = $1
            ORDER BY sample_at_ms, driver_id
            """,
            race_id,
        )
        if not samples:
            raise _MissingLayout()

        # 4. Fetch driver + team metadata via results table
        driver_rows = await conn.fetch(
            """
            SELECT
                d.driver_id,
                d.code,
                d.forename,
                d.surname,
                res.team_id
            FROM stats.drivers d
            JOIN stats.results res ON res.driver_id = d.driver_id
            WHERE res.race_id = $1
            """,
            race_id,
        )
        driver_meta: dict[str, dict] = {row["driver_id"]: dict(row) for row in driver_rows}

        # 5. Reshape into columnar format: one list per attribute per driver
        driver_cols: dict[str, dict] = defaultdict(
            lambda: {"x": [], "y": [], "status": []}
        )
        all_ms: list[int] = []

        for s in samples:
            did = s["driver_id"]
            driver_cols[did]["x"].append(s["x_dm"])
            driver_cols[did]["y"].append(s["y_dm"])
            driver_cols[did]["status"].append(s["status"])
            all_ms.append(s["sample_at_ms"])

        duration_ms = max(all_ms) - min(all_ms) if all_ms else 0

        # 6. Decode JSONB columns (asyncpg returns Python objects for JSONB)
        centerline = layout_row["centerline_points"]
        bounding_box = layout_row["bounding_box"]
        if isinstance(centerline, str):
            import json as _json
            centerline = _json.loads(centerline)
        if isinstance(bounding_box, str):
            import json as _json
            bounding_box = _json.loads(bounding_box)

        drivers = []
        for driver_id, cols in driver_cols.items():
            meta = driver_meta.get(driver_id, {})
            drivers.append({
                "driver_id": driver_id,
                "code": meta.get("code"),
                "forename": meta.get("forename", ""),
                "surname": meta.get("surname", ""),
                "team_id": meta.get("team_id"),
                "team_color": None,  # looked up client-side via team-colors.ts
                "samples": cols,
            })

        return {
            "race_id": race_id,
            "race_name": race_row["name"],
            "circuit_id": race_row["circuit_id"],
            "duration_ms": duration_ms,
            "sample_interval_ms": 250,
            "track": {
                "centerline": centerline,
                "bounding_box": bounding_box,
            },
            "drivers": drivers,
        }

    try:
        data = await cached_or_compute(key, ttl, compute)
    except _MissingLayout:
        raise HTTPException(
            status_code=404,
            detail="Replay data not yet ingested for this race",
        )

    if data is None:
        raise HTTPException(status_code=404, detail=f"Race '{race_id}' not found")
    return data
