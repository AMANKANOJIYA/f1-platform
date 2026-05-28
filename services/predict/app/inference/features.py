"""
Feature construction at inference time.

Must produce feature vectors in EXACTLY the same order and with the same
transformations as training (feature_engineering.py). Any divergence = skew.
"""

from __future__ import annotations

import numpy as np
import asyncpg
from loguru import logger

from .constants import (
    COMPOUND_MAP,
    LAPTIME_COMPOUND_DUMMIES,
    LAPTIME_FEATURE_COLS,
    LAPTIME_FULL_FEATURE_COLS,
    NAN_SENTINEL,
    PIT_STOP_HEURISTIC,
    RACETIME_FEATURE_COLS,
)

_COMPOUND_DUMMY_NAMES = [c.replace("compound_", "") for c in LAPTIME_COMPOUND_DUMMIES]


async def build_laptime_features_batch(
    conn: asyncpg.Connection,
    race_id: str,
    driver_id: str,
    laps: list[dict],
    season: int,
) -> np.ndarray:
    """
    Build feature matrix for all laps of a driver at once (N, 23).

    Each element in `laps` must have: lap_number, compound, tire_age_laps.
    Returns array shaped (len(laps), 23).
    """
    row = await conn.fetchrow(_DRIVER_CIRCUIT_SQL, driver_id, race_id)
    if row is None:
        row = {}

    circuit_id = row.get("circuit_id")
    dob = row.get("dob")
    race_date = row.get("race_date")

    driver_age = _compute_age(dob, race_date)
    circuit_median_dry = _float_or_sentinel(row.get("fdc_median_dry"))
    circuit_median_wet = _float_or_sentinel(row.get("fdc_median_wet"))
    circuit_fastest = _float_or_sentinel(row.get("fdc_fastest"))
    circuit_races = _float_or_sentinel(row.get("fdc_races"))
    field_median = _float_or_sentinel(row.get("fcs_field_median"))
    field_p10 = _float_or_sentinel(row.get("fcs_field_p10"))

    weather = await conn.fetchrow(_WEATHER_SQL, race_id)
    if weather:
        is_dry = 0.0 if weather["is_wet"] else 1.0
        air_temp = float(weather["avg_air_temp"]) if weather["avg_air_temp"] is not None else NAN_SENTINEL
        track_temp = float(weather["avg_track_temp"]) if weather["avg_track_temp"] is not None else NAN_SENTINEL
    else:
        is_dry = 1.0
        air_temp = float(NAN_SENTINEL)
        track_temp = float(NAN_SENTINEL)

    n_laps = len(laps)
    features = np.full((n_laps, len(LAPTIME_FULL_FEATURE_COLS)), NAN_SENTINEL, dtype=np.float32)

    deg_cache: dict[str, float] = {}
    for compound in {lap["compound"] for lap in laps}:
        deg_row = await conn.fetchrow(
            _TIRE_DEG_SQL, driver_id, circuit_id or "", compound
        )
        deg_cache[compound] = float(deg_row["deg"]) if deg_row and deg_row["deg"] is not None else NAN_SENTINEL

    for i, lap in enumerate(laps):
        lap_num = lap["lap_number"]
        compound = lap["compound"]
        tire_age = lap["tire_age_laps"]

        # 15 base features — same order as LAPTIME_FEATURE_COLS
        features[i, 0] = driver_age
        features[i, 1] = circuit_median_dry
        features[i, 2] = circuit_median_wet
        features[i, 3] = circuit_fastest
        features[i, 4] = circuit_races
        features[i, 5] = field_median
        features[i, 6] = field_p10
        features[i, 7] = float(tire_age)
        features[i, 8] = deg_cache.get(compound, NAN_SENTINEL)
        features[i, 9] = float(lap_num)
        features[i, 10] = is_dry
        features[i, 11] = air_temp
        features[i, 12] = track_temp
        features[i, 13] = 1.0 if lap_num == 1 else 0.0
        features[i, 14] = float(season)

        # 8 compound dummies — one-hot, alphabetical order
        for j, dummy_name in enumerate(_COMPOUND_DUMMY_NAMES):
            features[i, 15 + j] = 1.0 if compound == dummy_name else 0.0

    return features


async def build_racetime_features(
    conn: asyncpg.Connection,
    race_id: str,
    driver_id: str,
    predicted_avg_lap_ms: float,
    season: int,
) -> np.ndarray:
    """Build feature vector for Layer 2 (1, 12)."""
    row = await conn.fetchrow(_DRIVER_RACE_SQL, driver_id, race_id)
    if row is None:
        row = {}

    grid = float(row.get("grid") or 20)
    if grid == 0:
        grid = 20.0

    quali_best = row.get("quali_best_ms")
    pole_ms = row.get("pole_ms")
    if quali_best is not None and pole_ms is not None:
        quali_gap = float(quali_best) - float(pole_ms)
    else:
        quali_gap = float(NAN_SENTINEL)

    weather = await conn.fetchrow(_WEATHER_SQL, race_id)
    is_dry = 1.0
    forecast_temp = float(NAN_SENTINEL)
    if weather:
        is_dry = 0.0 if weather["is_wet"] else 1.0
        forecast_temp = float(weather["avg_air_temp"]) if weather["avg_air_temp"] is not None else NAN_SENTINEL

    form = await conn.fetchrow(_DRIVER_FORM_SQL, driver_id, race_id)
    avg_pos = _float_or_sentinel(form.get("avg_pos") if form else None)
    finish_rate = _float_or_sentinel(form.get("finish_rate") if form else None)
    champ_pos = _float_or_sentinel(form.get("champ_pos") if form else None)

    circuit_id = row.get("circuit_id", "")
    total_laps = await _resolve_total_laps_for_features(conn, circuit_id or "", season)

    pit_stops = float(PIT_STOP_HEURISTIC.get(circuit_id or "", 2))

    dob = row.get("dob")
    race_date = row.get("race_date")
    driver_age = _compute_age(dob, race_date)

    circuit_median_dry = _float_or_sentinel(row.get("fdc_median_dry"))

    # 12 features — same order as RACETIME_FEATURE_COLS
    features = np.array([[
        grid,
        quali_gap,
        is_dry,
        forecast_temp,
        avg_pos,
        finish_rate,
        champ_pos,
        total_laps,
        predicted_avg_lap_ms,
        pit_stops,
        driver_age,
        circuit_median_dry,
    ]], dtype=np.float32)

    features[features != features] = NAN_SENTINEL  # NaN → sentinel
    return features


def get_laptime_baseline(features_row: np.ndarray) -> float:
    """
    Reconstruct baseline for residual → absolute conversion.
    Fallback chain matches train_laptime.py lines 61-75:
      circuit_median_lap_dry_ms → field_median → circuit_fastest → global fallback
    """
    val = float(features_row[1])  # circuit_median_lap_dry_ms
    if val != NAN_SENTINEL:
        return val
    val = float(features_row[5])  # field_median_lap_this_season_ms
    if val != NAN_SENTINEL:
        return val
    val = float(features_row[3])  # circuit_fastest_lap_ms
    if val != NAN_SENTINEL:
        return val
    return 90000.0  # ~1:30 global fallback


def _compute_age(dob, race_date) -> float:
    if dob is None or race_date is None:
        return float(NAN_SENTINEL)
    try:
        return (race_date - dob).days / 365.25
    except Exception:
        return float(NAN_SENTINEL)


def _float_or_sentinel(val) -> float:
    if val is None:
        return float(NAN_SENTINEL)
    try:
        f = float(val)
        return f if f == f else float(NAN_SENTINEL)  # NaN check
    except (TypeError, ValueError):
        return float(NAN_SENTINEL)


_DRIVER_CIRCUIT_SQL = """
SELECT
    r.circuit_id, r.race_date, d.dob,
    fdc.median_lap_dry_ms  AS fdc_median_dry,
    fdc.median_lap_wet_ms  AS fdc_median_wet,
    fdc.fastest_lap_ms     AS fdc_fastest,
    fdc.career_races_here  AS fdc_races,
    fcs.field_median_lap_dry_ms AS fcs_field_median,
    fcs.field_p10_lap_dry_ms    AS fcs_field_p10
FROM stats.races r
JOIN stats.drivers d ON d.driver_id = $1
LEFT JOIN pipelines.feature_driver_circuit fdc
    ON fdc.driver_id = $1 AND fdc.circuit_id = r.circuit_id
LEFT JOIN pipelines.feature_circuit_season fcs
    ON fcs.circuit_id = r.circuit_id AND fcs.season = r.season
WHERE r.race_id = $2
"""

_WEATHER_SQL = """
SELECT
    (SUM(CASE WHEN rainfall = TRUE THEN 1 ELSE 0 END)::real
     / NULLIF(COUNT(*), 0)) > 0.5 AS is_wet,
    AVG(air_temp_c)  AS avg_air_temp,
    AVG(track_temp_c) AS avg_track_temp
FROM stats.weather
WHERE race_id = $1 AND session_type = 'R'
"""

_TIRE_DEG_SQL = """
SELECT degradation_per_lap_ms AS deg
FROM pipelines.feature_driver_circuit_compound
WHERE driver_id = $1 AND circuit_id = $2 AND compound = $3
"""

_DRIVER_RACE_SQL = """
SELECT
    r.circuit_id, r.race_date, d.dob,
    q.position AS grid,
    COALESCE(q.q3_ms, q.q2_ms, q.q1_ms) AS quali_best_ms,
    pole.pole_ms,
    fdc.median_lap_dry_ms AS fdc_median_dry
FROM stats.races r
JOIN stats.drivers d ON d.driver_id = $1
LEFT JOIN stats.qualifying q
    ON q.race_id = $2 AND q.driver_id = $1
LEFT JOIN (
    SELECT race_id, MIN(COALESCE(q3_ms, q2_ms, q1_ms)) AS pole_ms
    FROM stats.qualifying
    WHERE race_id = $2
    GROUP BY race_id
) pole ON pole.race_id = r.race_id
LEFT JOIN pipelines.feature_driver_circuit fdc
    ON fdc.driver_id = $1 AND fdc.circuit_id = r.circuit_id
WHERE r.race_id = $2
"""

_DRIVER_FORM_SQL = """
SELECT
    recent_3_race_avg_position AS avg_pos,
    recent_3_race_finish_rate  AS finish_rate,
    championship_position      AS champ_pos
FROM pipelines.feature_driver_form
WHERE driver_id = $1 AND as_of_race_id = $2
"""

_TOTAL_LAPS_SQL = """
SELECT typical_race_distance_laps AS total_laps
FROM pipelines.feature_circuit_season
WHERE circuit_id = $1 AND season = $2
"""


async def _resolve_total_laps_for_features(
    conn: asyncpg.Connection, circuit_id: str, season: int
) -> float:
    """
    Resolve total laps for Layer 2 feature vector.
    Fallback: this season → most recent season → global median → 60.
    """
    row = await conn.fetchrow(_TOTAL_LAPS_SQL, circuit_id, season)
    if row and row["total_laps"]:
        return float(row["total_laps"])

    # Most recent season for this circuit
    row = await conn.fetchrow(
        """SELECT typical_race_distance_laps AS total_laps
           FROM pipelines.feature_circuit_season
           WHERE circuit_id = $1
           ORDER BY season DESC LIMIT 1""",
        circuit_id,
    )
    if row and row["total_laps"]:
        logger.info(f"racetime features total_laps fallback: most recent season for {circuit_id}")
        return float(row["total_laps"])

    # Global median
    row = await conn.fetchrow(
        """SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY max_lap) AS median_laps
           FROM (
               SELECT MAX(lap) AS max_lap
               FROM stats.lap_times
               GROUP BY race_id
           ) sub"""
    )
    if row and row["median_laps"]:
        logger.info(f"racetime features total_laps fallback: global median for {circuit_id}")
        return float(row["median_laps"])

    return 60.0
