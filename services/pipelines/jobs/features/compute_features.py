"""
Feature computation job — populates all 4 feature store tables.

Truncate-and-reload: features change with every new race, and we want
exact-current state, not incremental history. Full recompute is correct.

Entry point: run(pool) → total rows across all 4 tables.
"""

from __future__ import annotations

import time
from collections import defaultdict

import asyncpg
from loguru import logger


async def run(pool: asyncpg.Pool) -> int:
    started = time.perf_counter()
    total = 0

    n = await _compute_driver_circuit(pool)
    total += n
    logger.info(f"feature_driver_circuit: {n} rows")

    n = await _compute_driver_circuit_compound(pool)
    total += n
    logger.info(f"feature_driver_circuit_compound: {n} rows")

    n = await _compute_circuit_season(pool)
    total += n
    logger.info(f"feature_circuit_season: {n} rows")

    n = await _compute_driver_form(pool)
    total += n
    logger.info(f"feature_driver_form: {n} rows")

    elapsed = time.perf_counter() - started
    logger.info(f"compute_features complete total={total} elapsed={elapsed:.1f}s")
    return total


async def _compute_driver_circuit(pool: asyncpg.Pool) -> int:
    now_ms = int(time.time() * 1000)
    async with pool.acquire() as conn:
        await conn.execute("TRUNCATE pipelines.feature_driver_circuit")
        tag = await conn.execute(
            """
            WITH race_weather AS (
                SELECT
                    w.race_id,
                    (SUM(CASE WHEN w.rainfall = TRUE THEN 1 ELSE 0 END)::real
                     / NULLIF(COUNT(*), 0)) > 0.5 AS is_wet
                FROM stats.weather w
                WHERE w.session_type = 'R'
                GROUP BY w.race_id
            ),
            race_medians AS (
                SELECT race_id,
                       percentile_cont(0.5) WITHIN GROUP (ORDER BY time_ms) AS race_median_ms
                FROM stats.lap_times
                WHERE time_ms IS NOT NULL AND time_ms BETWEEN 50000 AND 200000
                GROUP BY race_id
            ),
            pit_detection AS (
                SELECT race_id, driver_id, lap, tire_life,
                       LAG(tire_life) OVER (PARTITION BY race_id, driver_id ORDER BY lap) AS prev_tl,
                       LEAD(tire_life) OVER (PARTITION BY race_id, driver_id ORDER BY lap) AS next_tl
                FROM stats.lap_times
                WHERE time_ms IS NOT NULL
            ),
            pit_laps AS (
                SELECT race_id, driver_id, lap FROM pit_detection
                WHERE (prev_tl IS NOT NULL AND tire_life < prev_tl AND lap > 1)
                   OR (next_tl IS NOT NULL AND next_tl < tire_life)
            ),
            clean_laps AS (
                SELECT
                    lt.driver_id,
                    r.circuit_id,
                    lt.time_ms,
                    COALESCE(rw.is_wet, FALSE) AS is_wet
                FROM stats.lap_times lt
                JOIN stats.races r ON r.race_id = lt.race_id
                LEFT JOIN race_weather rw ON rw.race_id = lt.race_id
                JOIN race_medians rm ON rm.race_id = lt.race_id
                WHERE lt.time_ms IS NOT NULL
                  AND lt.time_ms BETWEEN 50000 AND 200000
                  AND lt.time_ms BETWEEN 0.93 * rm.race_median_ms AND 1.07 * rm.race_median_ms
                  AND lt.lap > 1
                  AND NOT EXISTS (
                      SELECT 1 FROM pit_laps pl
                      WHERE pl.race_id = lt.race_id AND pl.driver_id = lt.driver_id AND pl.lap = lt.lap
                  )
            ),
            agg AS (
                SELECT
                    driver_id,
                    circuit_id,
                    (percentile_cont(0.5) WITHIN GROUP (ORDER BY time_ms)
                        FILTER (WHERE NOT is_wet))::bigint   AS median_lap_dry_ms,
                    (percentile_cont(0.5) WITHIN GROUP (ORDER BY time_ms)
                        FILTER (WHERE is_wet))::bigint       AS median_lap_wet_ms,
                    MIN(time_ms)::bigint                      AS fastest_lap_ms
                FROM clean_laps
                GROUP BY driver_id, circuit_id
            ),
            career AS (
                SELECT
                    res.driver_id,
                    r.circuit_id,
                    COUNT(DISTINCT res.race_id)                           AS career_races_here,
                    COUNT(*) FILTER (WHERE res.position = 1)              AS career_wins_here,
                    COUNT(*) FILTER (WHERE res.position BETWEEN 1 AND 3)  AS career_podiums_here
                FROM stats.results res
                JOIN stats.races r ON r.race_id = res.race_id
                WHERE res.race_id IN (SELECT DISTINCT race_id FROM stats.lap_times)
                GROUP BY res.driver_id, r.circuit_id
            )
            INSERT INTO pipelines.feature_driver_circuit
                (driver_id, circuit_id, median_lap_dry_ms, median_lap_wet_ms,
                 fastest_lap_ms, career_races_here, career_wins_here,
                 career_podiums_here, computed_at_ms)
            SELECT
                a.driver_id,
                a.circuit_id,
                a.median_lap_dry_ms,
                a.median_lap_wet_ms,
                a.fastest_lap_ms,
                COALESCE(c.career_races_here, 0),
                COALESCE(c.career_wins_here, 0),
                COALESCE(c.career_podiums_here, 0),
                $1
            FROM agg a
            LEFT JOIN career c
                ON c.driver_id = a.driver_id AND c.circuit_id = a.circuit_id
            """,
            now_ms,
        )
    return _parse_insert_count(tag)


async def _compute_driver_circuit_compound(pool: asyncpg.Pool) -> int:
    now_ms = int(time.time() * 1000)
    async with pool.acquire() as conn:
        await conn.execute("TRUNCATE pipelines.feature_driver_circuit_compound")
        tag = await conn.execute(
            """
            WITH race_medians AS (
                SELECT race_id,
                       percentile_cont(0.5) WITHIN GROUP (ORDER BY time_ms) AS race_median_ms
                FROM stats.lap_times
                WHERE time_ms IS NOT NULL AND time_ms BETWEEN 50000 AND 200000
                GROUP BY race_id
            ),
            pit_detection AS (
                SELECT race_id, driver_id, lap, tire_life,
                       LAG(tire_life) OVER (PARTITION BY race_id, driver_id ORDER BY lap) AS prev_tl,
                       LEAD(tire_life) OVER (PARTITION BY race_id, driver_id ORDER BY lap) AS next_tl
                FROM stats.lap_times
                WHERE time_ms IS NOT NULL
            ),
            pit_laps AS (
                SELECT race_id, driver_id, lap FROM pit_detection
                WHERE (prev_tl IS NOT NULL AND tire_life < prev_tl AND lap > 1)
                   OR (next_tl IS NOT NULL AND next_tl < tire_life)
            ),
            clean_laps AS (
                SELECT
                    lt.driver_id,
                    r.circuit_id,
                    lt.compound,
                    lt.tire_life,
                    lt.time_ms
                FROM stats.lap_times lt
                JOIN stats.races r ON r.race_id = lt.race_id
                JOIN race_medians rm ON rm.race_id = lt.race_id
                WHERE lt.time_ms IS NOT NULL
                  AND lt.time_ms BETWEEN 50000 AND 200000
                  AND lt.compound IS NOT NULL
                  AND lt.tire_life IS NOT NULL
                  AND lt.time_ms BETWEEN 0.93 * rm.race_median_ms AND 1.07 * rm.race_median_ms
                  AND lt.lap > 1
                  AND NOT EXISTS (
                      SELECT 1 FROM pit_laps pl
                      WHERE pl.race_id = lt.race_id AND pl.driver_id = lt.driver_id AND pl.lap = lt.lap
                  )
            )
            INSERT INTO pipelines.feature_driver_circuit_compound
                (driver_id, circuit_id, compound,
                 median_lap_at_age_0_ms, median_lap_at_age_5_ms,
                 median_lap_at_age_10_ms, median_lap_at_age_20_ms,
                 degradation_per_lap_ms, sample_count, computed_at_ms)
            SELECT
                driver_id, circuit_id, compound,
                (percentile_cont(0.5) WITHIN GROUP (ORDER BY time_ms)
                    FILTER (WHERE tire_life = 1))::bigint,
                (percentile_cont(0.5) WITHIN GROUP (ORDER BY time_ms)
                    FILTER (WHERE tire_life BETWEEN 4 AND 6))::bigint,
                (percentile_cont(0.5) WITHIN GROUP (ORDER BY time_ms)
                    FILTER (WHERE tire_life BETWEEN 9 AND 11))::bigint,
                (percentile_cont(0.5) WITHIN GROUP (ORDER BY time_ms)
                    FILTER (WHERE tire_life BETWEEN 19 AND 21))::bigint,
                regr_slope(time_ms, tire_life)::integer,
                COUNT(*)::integer,
                $1
            FROM clean_laps
            GROUP BY driver_id, circuit_id, compound
            HAVING COUNT(*) >= 5
            """,
            now_ms,
        )
    return _parse_insert_count(tag)


async def _compute_circuit_season(pool: asyncpg.Pool) -> int:
    now_ms = int(time.time() * 1000)
    async with pool.acquire() as conn:
        await conn.execute("TRUNCATE pipelines.feature_circuit_season")
        tag = await conn.execute(
            """
            WITH race_weather AS (
                SELECT
                    w.race_id,
                    (SUM(CASE WHEN w.rainfall = TRUE THEN 1 ELSE 0 END)::real
                     / NULLIF(COUNT(*), 0)) > 0.5 AS is_wet
                FROM stats.weather w
                WHERE w.session_type = 'R'
                GROUP BY w.race_id
            ),
            race_medians AS (
                SELECT race_id,
                       percentile_cont(0.5) WITHIN GROUP (ORDER BY time_ms) AS race_median_ms
                FROM stats.lap_times
                WHERE time_ms IS NOT NULL AND time_ms BETWEEN 50000 AND 200000
                GROUP BY race_id
            ),
            pit_detection AS (
                SELECT race_id, driver_id, lap, tire_life,
                       LAG(tire_life) OVER (PARTITION BY race_id, driver_id ORDER BY lap) AS prev_tl,
                       LEAD(tire_life) OVER (PARTITION BY race_id, driver_id ORDER BY lap) AS next_tl
                FROM stats.lap_times
                WHERE time_ms IS NOT NULL
            ),
            pit_laps AS (
                SELECT race_id, driver_id, lap FROM pit_detection
                WHERE (prev_tl IS NOT NULL AND tire_life < prev_tl AND lap > 1)
                   OR (next_tl IS NOT NULL AND next_tl < tire_life)
            ),
            clean_laps AS (
                SELECT
                    r.circuit_id,
                    r.season,
                    lt.time_ms
                FROM stats.lap_times lt
                JOIN stats.races r ON r.race_id = lt.race_id
                LEFT JOIN race_weather rw ON rw.race_id = lt.race_id
                JOIN race_medians rm ON rm.race_id = lt.race_id
                WHERE lt.time_ms IS NOT NULL
                  AND lt.time_ms BETWEEN 50000 AND 200000
                  AND COALESCE(rw.is_wet, FALSE) = FALSE
                  AND lt.time_ms BETWEEN 0.93 * rm.race_median_ms AND 1.07 * rm.race_median_ms
                  AND lt.lap > 1
                  AND NOT EXISTS (
                      SELECT 1 FROM pit_laps pl
                      WHERE pl.race_id = lt.race_id AND pl.driver_id = lt.driver_id AND pl.lap = lt.lap
                  )
            ),
            race_max_laps AS (
                SELECT
                    r.circuit_id,
                    r.season,
                    r.race_id,
                    MAX(lt.lap) AS max_lap
                FROM stats.lap_times lt
                JOIN stats.races r ON r.race_id = lt.race_id
                GROUP BY r.circuit_id, r.season, r.race_id
            ),
            typical_laps AS (
                SELECT
                    circuit_id,
                    season,
                    (percentile_cont(0.5) WITHIN GROUP (ORDER BY max_lap))::integer
                        AS typical_race_distance_laps
                FROM race_max_laps
                GROUP BY circuit_id, season
            )
            INSERT INTO pipelines.feature_circuit_season
                (circuit_id, season, field_median_lap_dry_ms, field_p10_lap_dry_ms,
                 field_p90_lap_dry_ms, typical_race_distance_laps, computed_at_ms)
            SELECT
                cl.circuit_id,
                cl.season,
                (percentile_cont(0.5) WITHIN GROUP (ORDER BY cl.time_ms))::bigint,
                (percentile_cont(0.1) WITHIN GROUP (ORDER BY cl.time_ms))::bigint,
                (percentile_cont(0.9) WITHIN GROUP (ORDER BY cl.time_ms))::bigint,
                tl.typical_race_distance_laps,
                $1
            FROM clean_laps cl
            LEFT JOIN typical_laps tl
                ON tl.circuit_id = cl.circuit_id AND tl.season = cl.season
            GROUP BY cl.circuit_id, cl.season, tl.typical_race_distance_laps
            """,
            now_ms,
        )
    return _parse_insert_count(tag)


async def _compute_driver_form(pool: asyncpg.Pool) -> int:
    """Compute rolling-window driver form features in Python."""
    now_ms = int(time.time() * 1000)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT
                r.race_id, r.race_date, r.season, r.round,
                res.driver_id, res.position, res.position_order,
                res.status_id, res.points
            FROM stats.results res
            JOIN stats.races r ON r.race_id = res.race_id
            WHERE res.race_id IN (SELECT DISTINCT race_id FROM stats.lap_times)
            ORDER BY r.race_date, r.round, res.driver_id
            """
        )

    if not rows:
        return 0

    race_order: list[str] = []
    seen_races: set[str] = set()
    for r in rows:
        if r["race_id"] not in seen_races:
            race_order.append(r["race_id"])
            seen_races.add(r["race_id"])

    race_idx = {rid: i for i, rid in enumerate(race_order)}

    driver_results: dict[str, list] = defaultdict(list)
    for r in rows:
        driver_results[r["driver_id"]].append(dict(r))

    race_season: dict[str, int] = {}
    for r in rows:
        race_season[r["race_id"]] = r["season"]

    cum_points: dict[tuple[int, str], float] = defaultdict(float)
    race_points: dict[str, dict[str, float]] = defaultdict(dict)
    for r in rows:
        race_points[r["race_id"]][r["driver_id"]] = float(r["points"])

    champ_at_race: dict[tuple[str, str], int] = {}
    running_points: dict[tuple[int, str], float] = defaultdict(float)
    for rid in race_order:
        season = race_season[rid]
        for did, pts in race_points[rid].items():
            running_points[(season, did)] += pts

        season_drivers = [
            (did, pts) for (s, did), pts in running_points.items() if s == season
        ]
        season_drivers.sort(key=lambda x: -x[1])
        for rank, (did, _) in enumerate(season_drivers, 1):
            champ_at_race[(did, rid)] = rank

    form_rows = []
    for driver_id, results in driver_results.items():
        results.sort(key=lambda x: race_idx[x["race_id"]])
        for i, res in enumerate(results):
            rid = res["race_id"]
            prev_results = results[max(0, i - 3):i]

            if not prev_results:
                avg_pos = None
                finish_rate = None
            else:
                positions = [
                    r["position_order"]
                    for r in prev_results
                    if r["position_order"] is not None
                ]
                avg_pos = sum(positions) / len(positions) if positions else None

                finished_count = sum(
                    1 for r in prev_results if r["position"] is not None
                )
                finish_rate = finished_count / len(prev_results)

            champ_pos = champ_at_race.get((driver_id, rid))

            form_rows.append((
                driver_id,
                rid,
                avg_pos,
                finish_rate,
                champ_pos,
                now_ms,
            ))

    async with pool.acquire() as conn:
        await conn.execute("TRUNCATE pipelines.feature_driver_form")
        await conn.executemany(
            """
            INSERT INTO pipelines.feature_driver_form
                (driver_id, as_of_race_id, recent_3_race_avg_position,
                 recent_3_race_finish_rate, championship_position, computed_at_ms)
            VALUES ($1, $2, $3, $4, $5, $6)
            """,
            form_rows,
        )

    return len(form_rows)


def _parse_insert_count(tag: str) -> int:
    """Extract row count from asyncpg command tag like 'INSERT 0 1234'."""
    parts = tag.split()
    if len(parts) >= 3 and parts[0] == "INSERT":
        return int(parts[2])
    return 0
