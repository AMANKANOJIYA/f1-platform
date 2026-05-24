"""Diagnostic script: inspect laptime feature matrix for data quality issues."""

import asyncio
import os
import sys

import asyncpg
import numpy as np
import pandas as pd

sys.path.insert(0, "/app")

from jobs.training.feature_engineering import (
    _LAPTIME_SQL,
    LAPTIME_FEATURE_COLS,
    COMPOUND_MAP,
    NAN_SENTINEL,
    build_laptime_features,
    get_laptime_feature_cols,
)
from jobs.training.splits import variant_c_split


async def main():
    dsn = os.environ.get(
        "POSTGRES_DSN",
        f"postgresql://{os.environ['POSTGRES_USER']}:{os.environ['POSTGRES_PASSWORD']}"
        f"@{os.environ.get('POSTGRES_HOST','localhost')}:5432/{os.environ['POSTGRES_DB']}",
    )
    pool = await asyncpg.create_pool(dsn, min_size=1, max_size=2)

    # --- Raw SQL rows (before Python transforms) ---
    async with pool.acquire() as conn:
        rows = await conn.fetch(_LAPTIME_SQL)
    raw_df = pd.DataFrame([dict(r) for r in rows])

    print("=" * 70)
    print("PART A: RAW SQL OUTPUT (before Python transforms)")
    print("=" * 70)
    print(f"Shape: {raw_df.shape}")
    print()

    # NULL rates in raw SQL columns
    sql_cols = [
        "time_ms", "compound", "tire_life", "dob",
        "is_wet", "race_air_temp", "race_track_temp",
        "fdc_median_dry", "fdc_median_wet", "fdc_fastest", "fdc_races",
        "fdcc_deg",
        "fcs_field_median", "fcs_field_p10",
        "fdf_avg_pos", "fdf_finish_rate", "fdf_champ_pos",
    ]
    print("NULL rates in raw SQL columns:")
    for col in sql_cols:
        if col in raw_df.columns:
            null_count = raw_df[col].isna().sum()
            null_pct = 100 * null_count / len(raw_df)
            print(f"  {col:40s}: {null_count:>8d} nulls ({null_pct:5.1f}%)")
    print()

    # --- Build features via the actual pipeline ---
    print("=" * 70)
    print("PART B: FEATURE MATRIX (after build_laptime_features)")
    print("=" * 70)
    df = await build_laptime_features(pool)
    feature_cols = get_laptime_feature_cols(df)
    print(f"Shape: {df.shape}")
    print(f"Feature columns ({len(feature_cols)}): {feature_cols}")
    print()

    # Sentinel rates in feature columns
    print("Sentinel (-1) rates in feature columns:")
    for col in feature_cols:
        sentinel_count = (df[col] == NAN_SENTINEL).sum()
        sentinel_pct = 100 * sentinel_count / len(df)
        print(f"  {col:40s}: {sentinel_count:>8d} sentinels ({sentinel_pct:5.1f}%)")
    print()

    # Descriptive stats
    print("Feature descriptive statistics:")
    print(df[feature_cols + ["target"]].describe().to_string())
    print()

    # Nunique
    print("Feature nunique:")
    for col in feature_cols + ["target"]:
        print(f"  {col:40s}: {df[col].nunique():>8d}")
    print()

    # Target distribution
    print("Target (time_ms) distribution:")
    print(df["target"].describe().to_string())
    print()

    # --- Correlations with target ---
    print("=" * 70)
    print("PART C: CORRELATIONS WITH TARGET")
    print("=" * 70)
    corr = df[feature_cols + ["target"]].corr()["target"].drop("target").sort_values(
        key=abs, ascending=False
    )
    print("Top features by |correlation| with target:")
    for feat, val in corr.items():
        print(f"  {feat:40s}: {val:+.4f}")
    print()

    # --- Train/Val/Test split inspection ---
    print("=" * 70)
    print("PART D: TRAIN/VAL/TEST SPLIT")
    print("=" * 70)
    train_df, val_df, test_df = variant_c_split(df)
    for name, split_df in [("train", train_df), ("val", val_df), ("test", test_df)]:
        print(f"\n{name}: {len(split_df)} rows")
        if len(split_df) > 0:
            print(f"  seasons: {sorted(split_df['season'].unique())}")
            print(f"  target mean={split_df['target'].mean():.1f} "
                  f"std={split_df['target'].std():.1f} "
                  f"min={split_df['target'].min():.1f} "
                  f"max={split_df['target'].max():.1f}")
            # Sentinel rate in critical features for this split
            for col in ["circuit_median_lap_dry_ms", "field_median_lap_this_season_ms", "tire_deg_baseline_ms"]:
                if col in split_df.columns:
                    pct = 100 * (split_df[col] == NAN_SENTINEL).sum() / len(split_df)
                    print(f"  {col} sentinel rate: {pct:.1f}%")
    print()

    # --- Head rows ---
    print("=" * 70)
    print("PART E: SAMPLE ROWS")
    print("=" * 70)
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 200)
    print(df[feature_cols + ["target"]].head(10).to_string())
    print()

    # --- Check: circuit_median_lap_dry_ms vs target scatter ---
    print("=" * 70)
    print("PART F: CIRCUIT BASELINE vs TARGET (sanity)")
    print("=" * 70)
    valid = df[df["circuit_median_lap_dry_ms"] != NAN_SENTINEL]
    if len(valid) > 0:
        corr_val = valid["circuit_median_lap_dry_ms"].corr(valid["target"])
        print(f"circuit_median_lap_dry_ms vs target correlation (non-sentinel only): {corr_val:.4f}")
        print(f"  n_valid = {len(valid)} ({100*len(valid)/len(df):.1f}%)")
        residual = valid["target"] - valid["circuit_median_lap_dry_ms"]
        print(f"  residual (target - baseline): mean={residual.mean():.1f} std={residual.std():.1f}")
    else:
        print("ALL rows have sentinel for circuit_median_lap_dry_ms!")
    print()

    await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
