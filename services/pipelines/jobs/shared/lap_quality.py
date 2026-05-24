"""
Lap quality filters for feature computation and training.

Removes anomalous laps: within-race outliers, in-laps, out-laps, first laps.
Used by both SQL (feature store) and pandas (training pipeline).
"""

from __future__ import annotations

import pandas as pd
from loguru import logger


def apply_lap_quality_filters(
    df: pd.DataFrame,
    *,
    race_id_col: str = "race_id",
    time_col: str = "time_ms",
    driver_col: str = "driver_id",
    tire_life_col: str = "tire_life",
    lap_col: str = "lap",
) -> tuple[pd.DataFrame, dict]:
    total_before = len(df)

    race_median = df.groupby(race_id_col)[time_col].transform("median")
    outlier_mask = ~df[time_col].between(0.93 * race_median, 1.07 * race_median)
    outlier_count = int(outlier_mask.sum())

    first_lap_mask = df[lap_col] == 1
    first_lap_count = int(first_lap_mask.sum())

    sorted_df = df.sort_values([driver_col, race_id_col, lap_col])
    prev_tl = sorted_df.groupby([race_id_col, driver_col])[tire_life_col].shift(1)
    next_tl = sorted_df.groupby([race_id_col, driver_col])[tire_life_col].shift(-1)

    out_lap_mask = prev_tl.notna() & (sorted_df[tire_life_col] < prev_tl) & (sorted_df[lap_col] > 1)
    in_lap_mask = next_tl.notna() & (next_tl < sorted_df[tire_life_col])

    out_lap_mask = out_lap_mask.reindex(df.index, fill_value=False)
    in_lap_mask = in_lap_mask.reindex(df.index, fill_value=False)

    out_lap_count = int(out_lap_mask.sum())
    in_lap_count = int(in_lap_mask.sum())

    drop_mask = outlier_mask | first_lap_mask | out_lap_mask | in_lap_mask
    filtered = df[~drop_mask]

    stats = {
        "total_before": total_before,
        "outlier_dropped": outlier_count,
        "first_lap_dropped": first_lap_count,
        "in_lap_dropped": in_lap_count,
        "out_lap_dropped": out_lap_count,
        "total_after": len(filtered),
    }
    logger.info(
        f"lap quality filter: {total_before} -> {len(filtered)} "
        f"(outlier={outlier_count} first={first_lap_count} "
        f"in={in_lap_count} out={out_lap_count})"
    )
    return filtered, stats


LAP_QUALITY_CTE = """\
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
)"""

LAP_QUALITY_JOIN = """\
JOIN race_medians rm ON rm.race_id = lt.race_id"""

LAP_QUALITY_WHERE = """\
AND lt.time_ms BETWEEN 0.93 * rm.race_median_ms AND 1.07 * rm.race_median_ms
                  AND lt.lap > 1
                  AND NOT EXISTS (
                      SELECT 1 FROM pit_laps pl
                      WHERE pl.race_id = lt.race_id AND pl.driver_id = lt.driver_id AND pl.lap = lt.lap
                  )"""
