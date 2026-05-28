from __future__ import annotations

import time

import numpy as np
import asyncpg
from loguru import logger

from .constants import NAN_SENTINEL, PIT_STOP_HEURISTIC
from .features import (
    build_laptime_features_batch,
    build_racetime_features,
    get_laptime_baseline,
)
from .strategy import compound_and_tire_age, get_stint_plan


async def predict_race_for_driver(
    conn: asyncpg.Connection,
    race_id: str,
    driver_id: str,
    laptime_model,
    racetime_model,
    circuit_id: str,
    total_laps: int,
    season: int,
    grid_position: int,
) -> dict:
    stint_plan = get_stint_plan(circuit_id, total_laps)

    laps = []
    for lap_num in range(1, total_laps + 1):
        compound, tire_age = compound_and_tire_age(stint_plan, lap_num)
        laps.append({
            "lap_number": lap_num,
            "compound": compound,
            "tire_age_laps": tire_age,
        })

    # Batched Layer 1: predict all laps at once
    features_matrix = await build_laptime_features_batch(
        conn, race_id, driver_id, laps, season
    )
    lap_residuals = laptime_model.predict(features_matrix)

    baselines = np.array(
        [get_laptime_baseline(features_matrix[i]) for i in range(len(laps))],
        dtype=np.float32,
    )
    lap_absolutes = lap_residuals + baselines

    avg_lap_ms = float(np.mean(lap_absolutes))

    # Layer 2
    race_features = await build_racetime_features(
        conn, race_id, driver_id, avg_lap_ms, season
    )
    race_residual = float(racetime_model.predict(race_features)[0])

    race_baseline_avg = float(race_features[0, 8])  # avg_lap_ms slot
    race_baseline_laps = float(race_features[0, 7])  # expected_total_laps slot
    if race_baseline_avg == NAN_SENTINEL or race_baseline_laps == NAN_SENTINEL:
        race_baseline = avg_lap_ms * total_laps
    else:
        race_baseline = race_baseline_avg * race_baseline_laps

    predicted_race_time_ms = race_residual + race_baseline

    stint_info = [
        {"compound": c, "start_lap": s, "end_lap": e}
        for c, s, e in stint_plan
    ]

    return {
        "driver_id": driver_id,
        "grid_position": grid_position,
        "predicted_race_time_ms": int(predicted_race_time_ms),
        "predicted_avg_lap_ms": int(avg_lap_ms),
        "predicted_lap_times_ms": [int(l) for l in lap_absolutes],
        "stint_plan": stint_info,
    }


async def predict_full_race(
    pool: asyncpg.Pool,
    race_id: str,
    laptime_model,
    racetime_model,
    laptime_version: str,
    racetime_version: str,
) -> dict:
    t_start = time.perf_counter()

    async with pool.acquire() as conn:
        # Race metadata
        t_meta = time.perf_counter()
        race = await conn.fetchrow(
            "SELECT circuit_id, season, race_date FROM stats.races WHERE race_id = $1",
            race_id,
        )
        if race is None:
            return None

        circuit_id = race["circuit_id"]
        season = race["season"]

        total_laps = await _resolve_total_laps(conn, circuit_id, season)

        meta_ms = (time.perf_counter() - t_meta) * 1000
        logger.info(f"predict {race_id}: metadata lookup {meta_ms:.0f}ms")

        # Driver list with fallback chain
        drivers, driver_meta, fallback_used = await _resolve_drivers(conn, race_id, season)
        if not drivers:
            return None

        logger.info(
            f"predict {race_id}: {len(drivers)} drivers via {fallback_used}"
        )

        # Per-driver predictions
        results = []
        for driver_id, grid_pos in drivers:
            t_driver = time.perf_counter()
            try:
                pred = await predict_race_for_driver(
                    conn, race_id, driver_id,
                    laptime_model, racetime_model,
                    circuit_id, total_laps, season, grid_pos,
                )
                results.append(pred)
            except Exception:
                logger.exception(f"predict {race_id}: failed for {driver_id}")
            driver_ms = (time.perf_counter() - t_driver) * 1000
            logger.debug(f"predict {race_id}: {driver_id} {driver_ms:.0f}ms")

    if not results:
        return None

    results.sort(key=lambda d: d["predicted_race_time_ms"])
    winner_time = results[0]["predicted_race_time_ms"]

    total_ms = (time.perf_counter() - t_start) * 1000
    logger.info(f"predict {race_id}: total {total_ms:.0f}ms for {len(results)} drivers")

    return {
        "race_id": race_id,
        "circuit_id": circuit_id,
        "season": season,
        "total_laps": total_laps,
        "predicted_at_ms": int(time.time() * 1000),
        "laptime_model_version": laptime_version,
        "racetime_model_version": racetime_version,
        "driver_fallback": fallback_used,
        "driver_meta": driver_meta,
        "winner": results[0]["driver_id"],
        "podium": [d["driver_id"] for d in results[:3]],
        "finishing_order": [
            {
                "position": i + 1,
                "driver_id": d["driver_id"],
                "grid_position": d["grid_position"],
                "predicted_race_time_ms": d["predicted_race_time_ms"],
                "gap_to_winner_ms": d["predicted_race_time_ms"] - winner_time,
                "predicted_avg_lap_ms": d["predicted_avg_lap_ms"],
                "stint_plan": d["stint_plan"],
            }
            for i, d in enumerate(results)
        ],
        "computation_time_ms": int(total_ms),
    }


async def _resolve_drivers(
    conn: asyncpg.Connection, race_id: str, season: int
) -> tuple[list[tuple[str, int]], dict[str, dict], str]:
    """
    Resolve driver list with grid positions and metadata (surname, team_id).
    Fallback chain:
      a) qualifying for this race (team from most recent results)
      b) most recent completed race in same season (single race, deduped)
      c) last race of previous season
      d) empty (caller returns 404)

    Returns: ([(driver_id, grid_pos), ...], {driver_id: {surname, team_id}}, fallback_label)
    """
    # (a) Qualifying for this race
    rows = await conn.fetch(
        """SELECT driver_id, position
           FROM stats.qualifying
           WHERE race_id = $1
           ORDER BY position""",
        race_id,
    )
    if rows:
        logger.info(f"driver fallback: using qualifying for {race_id}")
        driver_ids = [r["driver_id"] for r in rows]
        meta = await _fetch_driver_meta(conn, driver_ids, race_id, season)
        return [(r["driver_id"], r["position"] or 20) for r in rows], meta, "qualifying"

    # (b) Most recent completed race in same season — single race only
    fallback_race = await conn.fetchval(
        """SELECT ra.race_id FROM stats.races ra
           WHERE ra.season = $1
             AND ra.race_date < (SELECT race_date FROM stats.races WHERE race_id = $2)
           ORDER BY ra.race_date DESC LIMIT 1""",
        season, race_id,
    )
    if fallback_race:
        rows = await conn.fetch(
            """SELECT r2.driver_id, r2.position AS grid, r2.team_id,
                      d.surname
               FROM stats.results r2
               JOIN stats.drivers d ON d.driver_id = r2.driver_id
               WHERE r2.race_id = $1
               AND r2.position IS NOT NULL
               ORDER BY r2.position""",
            fallback_race,
        )
        if rows:
            logger.info(f"driver fallback: using most recent {season} race {fallback_race} ({len(rows)} drivers)")
            meta = {r["driver_id"]: {"surname": r["surname"], "team_id": r["team_id"] or ""} for r in rows}
            return [(r["driver_id"], r["grid"] or 20) for r in rows], meta, "recent_race_same_season"

    # (c) Last race of previous season
    prev_race = await conn.fetchval(
        """SELECT ra.race_id FROM stats.races ra
           WHERE ra.season = $1
           ORDER BY ra.race_date DESC LIMIT 1""",
        season - 1,
    )
    if prev_race:
        rows = await conn.fetch(
            """SELECT r2.driver_id, r2.position AS grid, r2.team_id,
                      d.surname
               FROM stats.results r2
               JOIN stats.drivers d ON d.driver_id = r2.driver_id
               WHERE r2.race_id = $1
               AND r2.position IS NOT NULL
               ORDER BY r2.position""",
            prev_race,
        )
        if rows:
            logger.info(f"driver fallback: using {season - 1} final race ({len(rows)} drivers)")
            meta = {r["driver_id"]: {"surname": r["surname"], "team_id": r["team_id"] or ""} for r in rows}
            return [(r["driver_id"], r["grid"] or 20) for r in rows], meta, "previous_season_final"

    # (d) No data
    logger.warning(f"driver fallback: no data found for {race_id} (season {season})")
    return [], {}, "none"


async def _fetch_driver_meta(
    conn: asyncpg.Connection,
    driver_ids: list[str],
    race_id: str,
    season: int,
) -> dict[str, dict]:
    """
    Fetch surname + team_id for a list of drivers.
    Used when drivers come from qualifying (which has no team_id column).
    Falls back to the most recent results entry for each driver.
    """
    rows = await conn.fetch(
        """SELECT DISTINCT ON (r.driver_id)
                  r.driver_id, r.team_id, d.surname
           FROM stats.results r
           JOIN stats.drivers d ON d.driver_id = r.driver_id
           JOIN stats.races ra ON ra.race_id = r.race_id
           WHERE r.driver_id = ANY($1)
             AND ra.season <= $2
           ORDER BY r.driver_id, ra.race_date DESC""",
        driver_ids, season,
    )
    return {r["driver_id"]: {"surname": r["surname"], "team_id": r["team_id"] or ""} for r in rows}


async def _resolve_total_laps(
    conn: asyncpg.Connection, circuit_id: str, season: int
) -> int:
    """
    Resolve total laps for a race.
    Fallback chain:
      a) feature_circuit_season for this circuit + season
      b) most recent season for this circuit
      c) global median across all races with lap data
      d) hardcoded 60
    """
    # (a) This circuit + season
    row = await conn.fetchrow(
        """SELECT typical_race_distance_laps AS laps
           FROM pipelines.feature_circuit_season
           WHERE circuit_id = $1 AND season = $2""",
        circuit_id, season,
    )
    if row and row["laps"]:
        return int(row["laps"])

    # (b) Most recent season for this circuit
    row = await conn.fetchrow(
        """SELECT typical_race_distance_laps AS laps
           FROM pipelines.feature_circuit_season
           WHERE circuit_id = $1
           ORDER BY season DESC LIMIT 1""",
        circuit_id,
    )
    if row and row["laps"]:
        logger.info(f"total_laps fallback: using most recent season for {circuit_id} ({int(row['laps'])} laps)")
        return int(row["laps"])

    # (c) Global median across all races with lap data
    row = await conn.fetchrow(
        """SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY max_lap) AS median_laps
           FROM (
               SELECT MAX(lap) AS max_lap
               FROM stats.lap_times
               GROUP BY race_id
           ) sub"""
    )
    if row and row["median_laps"]:
        laps = int(row["median_laps"])
        logger.info(f"total_laps fallback: using global median ({laps} laps) for unknown circuit {circuit_id}")
        return laps

    # (d) Hardcoded fallback
    logger.warning(f"total_laps fallback: using hardcoded 60 for {circuit_id}")
    return 60
