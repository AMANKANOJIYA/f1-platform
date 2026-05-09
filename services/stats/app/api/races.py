from __future__ import annotations

import math
from collections import defaultdict

import asyncpg
from fastapi import APIRouter, Depends, HTTPException

from .. import config, db
from ..cache import cached_or_compute
from ..models.race import RaceDetail, RaceSummary
from ..models.replay import LapData, ReplayDataResponse, StartFinish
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
    # :v2 forces re-cache after M2.5 extension deploy (adds laps, start_finish,
    # result fields).  Old :v1 keys in Redis expire with their 24h TTL naturally.
    return f"stats:race:{race_id}:replay-data:v2"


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

        # 4. Fetch driver + team metadata plus race result fields in one query.
        #    grid=0 → pit-lane start → exposed as null in response (per spec).
        driver_rows = await conn.fetch(
            """
            SELECT
                d.driver_id,
                d.code,
                d.forename,
                d.surname,
                res.team_id,
                res.grid,
                res.position                AS final_position,
                sc.status_text              AS final_status,
                res.points::float           AS final_points,
                res.rank                    AS fastest_lap_rank
            FROM stats.drivers  d
            JOIN stats.results  res ON res.driver_id = d.driver_id
            JOIN stats.status_codes sc ON sc.status_id = res.status_id
            WHERE res.race_id = $1
            """,
            race_id,
        )
        driver_meta: dict[str, dict] = {row["driver_id"]: dict(row) for row in driver_rows}

        # 5. Fetch lap-by-lap data with cumulative gap to leader.
        #    Single CTE: window SUM gives per-driver cumulative time; GROUP BY lap
        #    gives minimum cumulative time at each lap (= leader's time).
        #    Gap for leader = 0; gap for others = positive integer ms.
        #    Drivers absent from a lap (DNF before it) simply have no row → laps list
        #    ends naturally at their last completed lap.
        lap_rows = await conn.fetch(
            """
            WITH cum AS (
                SELECT
                    driver_id,
                    lap                               AS lap_number,
                    time_ms                           AS lap_time_ms,
                    compound,
                    tire_life,
                    sector1_ms,
                    sector2_ms,
                    sector3_ms,
                    COALESCE(is_personal_best, false) AS is_personal_best,
                    SUM(time_ms) OVER (
                        PARTITION BY driver_id
                        ORDER BY lap
                    )                                 AS cum_ms
                FROM stats.lap_times
                WHERE race_id = $1
            ),
            leader_per_lap AS (
                SELECT lap_number, MIN(cum_ms) AS leader_cum_ms
                FROM cum
                GROUP BY lap_number
            )
            SELECT
                c.driver_id,
                c.lap_number,
                c.lap_time_ms,
                c.compound,
                c.tire_life,
                c.sector1_ms,
                c.sector2_ms,
                c.sector3_ms,
                c.is_personal_best,
                (c.cum_ms - l.leader_cum_ms) AS gap_to_leader_at_end_ms
            FROM cum c
            JOIN leader_per_lap l USING (lap_number)
            ORDER BY c.driver_id, c.lap_number
            """,
            race_id,
        )

        # Group lap rows by driver_id.
        driver_laps: dict[str, list[dict]] = defaultdict(list)
        for row in lap_rows:
            driver_laps[row["driver_id"]].append({
                "lap_number":              row["lap_number"],
                "lap_time_ms":             row["lap_time_ms"],
                "compound":                row["compound"],
                "tire_life":               row["tire_life"],
                "sector1_ms":              row["sector1_ms"],
                "sector2_ms":              row["sector2_ms"],
                "sector3_ms":              row["sector3_ms"],
                "is_personal_best":        row["is_personal_best"],
                "gap_to_leader_at_end_ms": row["gap_to_leader_at_end_ms"],
            })

        # 6. Reshape position samples into columnar format per driver.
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

        # 7. Derive start/finish location from first valid GPS samples.
        #    Try drivers in finish order (P1 first, then P2, etc.).
        #    For each driver, need at least 2 consecutive valid (status=0,
        #    non-zero) samples to compute position + heading unit vector.
        start_finish: dict | None = None
        finish_order_rows = await conn.fetch(
            """
            SELECT driver_id FROM stats.results
            WHERE race_id = $1
            ORDER BY position_order
            """,
            race_id,
        )

        for fo_row in finish_order_rows:
            did = fo_row["driver_id"]
            if did not in driver_cols:
                continue
            sf_rows = await conn.fetch(
                """
                SELECT x_dm, y_dm
                FROM stats.position_samples
                WHERE race_id = $1 AND driver_id = $2
                  AND status = 0 AND (x_dm != 0 OR y_dm != 0)
                ORDER BY sample_at_ms
                LIMIT 2
                """,
                race_id,
                did,
            )
            if len(sf_rows) >= 2:
                x0, y0 = sf_rows[0]["x_dm"], sf_rows[0]["y_dm"]
                dx = sf_rows[1]["x_dm"] - x0
                dy = sf_rows[1]["y_dm"] - y0
                length = math.hypot(dx, dy)
                if length > 0:
                    start_finish = {
                        "x_dm":       x0,
                        "y_dm":       y0,
                        "heading_dx": dx / length,
                        "heading_dy": dy / length,
                    }
                    break

        # 8. Decode JSONB columns (asyncpg returns Python objects for JSONB)
        centerline = layout_row["centerline_points"]
        bounding_box = layout_row["bounding_box"]
        if isinstance(centerline, str):
            import json as _json
            centerline = _json.loads(centerline)
        if isinstance(bounding_box, str):
            import json as _json
            bounding_box = _json.loads(bounding_box)

        # 9. Assemble per-driver response objects.
        drivers = []
        for driver_id, cols in driver_cols.items():
            meta = driver_meta.get(driver_id, {})
            grid = meta.get("grid")
            drivers.append({
                "driver_id":        driver_id,
                "code":             meta.get("code"),
                "forename":         meta.get("forename", ""),
                "surname":          meta.get("surname", ""),
                "team_id":          meta.get("team_id"),
                "team_color":       None,   # resolved client-side via team-colors.ts
                "samples":          cols,
                # Result fields — grid=0 is pit-lane start, surface as null
                "grid_position":    grid if grid else None,
                "final_position":   meta.get("final_position"),
                "final_status":     meta.get("final_status", ""),
                "final_points":     meta.get("final_points", 0.0),
                "fastest_lap_rank": meta.get("fastest_lap_rank"),
                # Lap-by-lap data (empty list for pre-M2 races with no lap_times)
                "laps":             driver_laps.get(driver_id, []),
            })

        return {
            "race_id":           race_id,
            "race_name":         race_row["name"],
            "circuit_id":        race_row["circuit_id"],
            "duration_ms":       duration_ms,
            "sample_interval_ms": 250,
            "track": {
                "centerline":   centerline,
                "bounding_box": bounding_box,
            },
            "start_finish": start_finish,
            "drivers":       drivers,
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
