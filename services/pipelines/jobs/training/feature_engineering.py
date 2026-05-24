"""
Feature-vector construction for training jobs.

build_laptime_features  — per-lap granularity (Layer 1)
build_racetime_features — per-driver-per-race granularity (Layer 2)

NaN sentinel: -1 (XGBoost handles natively but explicit is safer).
Session C predict endpoints must fill request-time features the same way.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import asyncpg
from loguru import logger

NAN_SENTINEL = -1

COMPOUND_MAP = {
    "SOFT": 0, "MEDIUM": 1, "HARD": 2,
    "INTERMEDIATE": 3, "WET": 4,
    "ULTRASOFT": 0, "SUPERSOFT": 0, "HYPERSOFT": 0,
    "SUPERHARD": 2,
}

# Hardcoded pit stop heuristic by circuit_id.
# Default 2 for unknown circuits.
PIT_STOP_HEURISTIC: dict[str, int] = {
    "monaco": 1, "singapore": 1, "hungaroring": 1,
    "zandvoort": 1, "albert_park": 1,
    "spa": 2, "silverstone": 2, "monza": 2, "jeddah": 2,
    "bahrain": 2, "suzuka": 2, "interlagos": 2,
    "red_bull_ring": 1, "yas_marina": 2, "losail": 2,
    "americas": 2, "rodriguez": 2, "villeneuve": 2,
    "baku": 2, "shanghai": 2, "miami": 2, "vegas": 2,
    "imola": 1, "catalunya": 2,
}

LAPTIME_FEATURE_COLS = [
    "driver_career_age_years",
    "circuit_median_lap_dry_ms",
    "circuit_median_lap_wet_ms",
    "circuit_fastest_lap_ms",
    "circuit_races_count",
    "field_median_lap_this_season_ms",
    "field_p10_lap_this_season_ms",
    "tire_age_laps",
    "tire_deg_baseline_ms",
    "lap_number",
    "is_dry",
    "air_temp_c",
    "track_temp_c",
    "is_first_lap",
    "season",
]

RACETIME_FEATURE_COLS = [
    "starting_grid_position",
    "qualifying_time_gap_to_pole_ms",
    "is_dry",
    "forecast_temp_c",
    "recent_3_race_avg_position",
    "recent_3_race_finish_rate",
    "championship_position",
    "expected_total_laps",
    "avg_lap_ms",
    "expected_pit_stop_count",
    "driver_career_age_years",
    "circuit_median_lap_dry_ms",
]


async def build_laptime_features(pool: asyncpg.Pool) -> pd.DataFrame:
    """
    Build feature matrix for Layer 1 (lap time prediction).
    Each row = one clean lap. Target = time_ms.

    Returns DataFrame with 16 numeric features + compound dummies + target + metadata.
    """
    async with pool.acquire() as conn:
        rows = await conn.fetch(_LAPTIME_SQL)

    if not rows:
        raise ValueError("No training data — lap_times or feature tables empty")

    df = pd.DataFrame([dict(r) for r in rows])
    logger.info(f"laptime raw rows: {len(df)}")

    from jobs.shared.lap_quality import apply_lap_quality_filters
    df, drop_stats = apply_lap_quality_filters(df)
    df = df.reset_index(drop=True)

    df["driver_career_age_years"] = df.apply(_driver_age, axis=1)
    df["circuit_median_lap_dry_ms"] = df["fdc_median_dry"].astype(float)
    df["circuit_median_lap_wet_ms"] = df["fdc_median_wet"].astype(float)
    df["circuit_fastest_lap_ms"] = df["fdc_fastest"].astype(float)
    df["circuit_races_count"] = df["fdc_races"].astype(float)
    df["field_median_lap_this_season_ms"] = df["fcs_field_median"].astype(float)
    df["field_p10_lap_this_season_ms"] = df["fcs_field_p10"].astype(float)
    df["tire_age_laps"] = df["tire_life"].astype(float)
    df["tire_deg_baseline_ms"] = df["fdcc_deg"].astype(float)
    df["lap_number"] = df["lap"].astype(float)
    df["is_dry"] = (~df["is_wet"].astype(bool)).astype(float)
    df["air_temp_c"] = df["race_air_temp"].astype(float)
    df["track_temp_c"] = df["race_track_temp"].astype(float)
    df["is_first_lap"] = (df["lap"] == 1).astype(float)
    df["season"] = df["season"].astype(float)

    df["compound_encoded"] = df["compound"].map(COMPOUND_MAP).fillna(1)
    compound_dummies = pd.get_dummies(df["compound"], prefix="compound").astype(float)

    for col in LAPTIME_FEATURE_COLS:
        df[col] = df[col].fillna(NAN_SENTINEL)

    df["target"] = df["time_ms"].astype(float)

    feature_df = pd.concat(
        [df[LAPTIME_FEATURE_COLS], compound_dummies],
        axis=1,
    )

    meta_cols = ["race_id", "driver_id", "lap", "race_date", "season", "is_wet"]
    for col in meta_cols:
        feature_df[col] = df[col]
    feature_df["target"] = df["target"]

    logger.info(
        f"laptime features: {len(feature_df)} rows, "
        f"{len(feature_df.columns) - len(meta_cols) - 1} features"
    )
    return feature_df


async def build_racetime_features(pool: asyncpg.Pool) -> pd.DataFrame:
    """
    Build feature matrix for Layer 2 (race time prediction).
    Each row = one (driver, race) finishing result. Target = race_time_ms.

    Uses ACTUAL avg_lap_ms from lap_times (ground truth), NOT predicted.
    """
    async with pool.acquire() as conn:
        rows = await conn.fetch(_RACETIME_SQL)

    if not rows:
        raise ValueError("No training data — results or feature tables empty")

    df = pd.DataFrame([dict(r) for r in rows])
    logger.info(f"racetime raw rows: {len(df)}")

    df["starting_grid_position"] = df["grid"].astype(float)
    df["starting_grid_position"] = df["starting_grid_position"].replace(0, 20)

    pole_by_race = df.groupby("race_id")["quali_best_ms"].transform("min")
    df["qualifying_time_gap_to_pole_ms"] = (
        df["quali_best_ms"].astype(float) - pole_by_race.astype(float)
    )

    df["is_dry"] = (~df["is_wet"].astype(bool)).astype(float)
    df["forecast_temp_c"] = df["race_air_temp"].astype(float)
    df["recent_3_race_avg_position"] = df["fdf_avg_pos"].astype(float)
    df["recent_3_race_finish_rate"] = df["fdf_finish_rate"].astype(float)
    df["championship_position"] = df["fdf_champ_pos"].astype(float)
    df["expected_total_laps"] = df["typical_race_distance_laps"].astype(float)
    df["avg_lap_ms"] = df["actual_avg_lap_ms"].astype(float)
    df["expected_pit_stop_count"] = df["circuit_id"].map(
        PIT_STOP_HEURISTIC
    ).fillna(2).astype(float)
    df["driver_career_age_years"] = df.apply(_driver_age, axis=1)
    df["circuit_median_lap_dry_ms"] = df["fdc_median_dry"].astype(float)

    for col in RACETIME_FEATURE_COLS:
        df[col] = df[col].fillna(NAN_SENTINEL)

    df["target"] = df["race_time_ms"].astype(float)

    feature_df = df[RACETIME_FEATURE_COLS].copy()
    meta_cols = ["race_id", "driver_id", "race_date", "season", "is_wet"]
    for col in meta_cols:
        feature_df[col] = df[col]
    feature_df["target"] = df["target"]

    logger.info(
        f"racetime features: {len(feature_df)} rows, "
        f"{len(RACETIME_FEATURE_COLS)} features"
    )
    return feature_df


def get_laptime_feature_cols(df: pd.DataFrame) -> list[str]:
    compound_cols = [c for c in df.columns if c.startswith("compound_")]
    return LAPTIME_FEATURE_COLS + compound_cols


def get_racetime_feature_cols() -> list[str]:
    return list(RACETIME_FEATURE_COLS)


def _driver_age(row) -> float:
    try:
        dob = row.get("dob")
        race_date = row.get("race_date")
        if dob is None or race_date is None or pd.isna(dob) or pd.isna(race_date):
            return NAN_SENTINEL
        return (race_date - dob).days / 365.25
    except Exception:
        return NAN_SENTINEL


_LAPTIME_SQL = """
SELECT
    lt.race_id, lt.driver_id, lt.lap, lt.time_ms,
    lt.compound, lt.tire_life,
    r.circuit_id, r.season, r.race_date,
    d.dob,
    COALESCE(rw.is_wet, FALSE)        AS is_wet,
    COALESCE(rw.avg_air_temp, -1)     AS race_air_temp,
    COALESCE(rw.avg_track_temp, -1)   AS race_track_temp,
    fdc.median_lap_dry_ms             AS fdc_median_dry,
    fdc.median_lap_wet_ms             AS fdc_median_wet,
    fdc.fastest_lap_ms                AS fdc_fastest,
    fdc.career_races_here             AS fdc_races,
    fdcc.degradation_per_lap_ms       AS fdcc_deg,
    fcs.field_median_lap_dry_ms       AS fcs_field_median,
    fcs.field_p10_lap_dry_ms          AS fcs_field_p10,
    fdf.recent_3_race_avg_position    AS fdf_avg_pos,
    fdf.recent_3_race_finish_rate     AS fdf_finish_rate,
    fdf.championship_position         AS fdf_champ_pos
FROM stats.lap_times lt
JOIN stats.races r ON r.race_id = lt.race_id
JOIN stats.drivers d ON d.driver_id = lt.driver_id
LEFT JOIN (
    SELECT
        race_id,
        (SUM(CASE WHEN rainfall = TRUE THEN 1 ELSE 0 END)::real
         / NULLIF(COUNT(*), 0)) > 0.5 AS is_wet,
        AVG(air_temp_c)                AS avg_air_temp,
        AVG(track_temp_c)              AS avg_track_temp
    FROM stats.weather
    WHERE session_type = 'R'
    GROUP BY race_id
) rw ON rw.race_id = lt.race_id
LEFT JOIN pipelines.feature_driver_circuit fdc
    ON fdc.driver_id = lt.driver_id AND fdc.circuit_id = r.circuit_id
LEFT JOIN pipelines.feature_driver_circuit_compound fdcc
    ON fdcc.driver_id = lt.driver_id AND fdcc.circuit_id = r.circuit_id
    AND fdcc.compound = lt.compound
LEFT JOIN pipelines.feature_circuit_season fcs
    ON fcs.circuit_id = r.circuit_id AND fcs.season = r.season
LEFT JOIN pipelines.feature_driver_form fdf
    ON fdf.driver_id = lt.driver_id AND fdf.as_of_race_id = lt.race_id
WHERE lt.time_ms IS NOT NULL
  AND lt.time_ms BETWEEN 50000 AND 200000
  AND lt.compound IS NOT NULL
"""

_RACETIME_SQL = """
SELECT
    res.race_id, res.driver_id,
    res.race_time_ms,
    res.grid,
    r.circuit_id, r.season, r.race_date,
    d.dob,
    COALESCE(q.q3_ms, q.q2_ms, q.q1_ms)  AS quali_best_ms,
    COALESCE(rw.is_wet, FALSE)             AS is_wet,
    COALESCE(rw.avg_air_temp, -1)          AS race_air_temp,
    fdc.median_lap_dry_ms                  AS fdc_median_dry,
    fcs.typical_race_distance_laps,
    fdf.recent_3_race_avg_position         AS fdf_avg_pos,
    fdf.recent_3_race_finish_rate          AS fdf_finish_rate,
    fdf.championship_position              AS fdf_champ_pos,
    lap_agg.avg_lap_ms                     AS actual_avg_lap_ms
FROM stats.results res
JOIN stats.races r ON r.race_id = res.race_id
JOIN stats.drivers d ON d.driver_id = res.driver_id
LEFT JOIN stats.qualifying q
    ON q.race_id = res.race_id AND q.driver_id = res.driver_id
LEFT JOIN (
    SELECT
        race_id,
        (SUM(CASE WHEN rainfall = TRUE THEN 1 ELSE 0 END)::real
         / NULLIF(COUNT(*), 0)) > 0.5 AS is_wet,
        AVG(air_temp_c)                AS avg_air_temp
    FROM stats.weather
    WHERE session_type = 'R'
    GROUP BY race_id
) rw ON rw.race_id = res.race_id
LEFT JOIN pipelines.feature_driver_circuit fdc
    ON fdc.driver_id = res.driver_id AND fdc.circuit_id = r.circuit_id
LEFT JOIN pipelines.feature_circuit_season fcs
    ON fcs.circuit_id = r.circuit_id AND fcs.season = r.season
LEFT JOIN pipelines.feature_driver_form fdf
    ON fdf.driver_id = res.driver_id AND fdf.as_of_race_id = res.race_id
LEFT JOIN (
    SELECT race_id, driver_id, AVG(time_ms) AS avg_lap_ms
    FROM stats.lap_times
    WHERE time_ms IS NOT NULL AND time_ms BETWEEN 50000 AND 200000
    GROUP BY race_id, driver_id
) lap_agg ON lap_agg.race_id = res.race_id AND lap_agg.driver_id = res.driver_id
WHERE res.race_time_ms IS NOT NULL
  AND res.position IS NOT NULL
  AND res.race_id IN (SELECT DISTINCT race_id FROM stats.lap_times)
  AND res.race_time_ms BETWEEN 4200000 AND 8400000
"""
