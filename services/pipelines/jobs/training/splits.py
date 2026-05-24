"""
Time-based train/test/validation splits (Variant C).

Never random-split time-series data — future-leakage corrupts evaluation.
"""

from __future__ import annotations

import pandas as pd


def variant_c_split(
    df: pd.DataFrame,
    season_col: str = "season",
    race_id_col: str = "race_id",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Variant C split:
      train: 2018-2024 + all of 2025 except last 3 races
      val:   last 3 races of 2025 (for early-stopping)
      test:  2026 races (current season hold-out)

    Falls back gracefully if 2026 data is absent (test = empty).
    """
    seasons = sorted(df[season_col].unique())
    max_season = max(seasons)

    test_mask = df[season_col] == max_season

    prior_df = df[~test_mask]
    if prior_df.empty:
        return df, pd.DataFrame(columns=df.columns), pd.DataFrame(columns=df.columns)

    prev_season = max_season - 1
    prev_season_df = prior_df[prior_df[season_col] == prev_season]
    if prev_season_df.empty:
        return prior_df, pd.DataFrame(columns=df.columns), df[test_mask]

    prev_races = sorted(prev_season_df[race_id_col].unique())
    val_races = set(prev_races[-3:]) if len(prev_races) >= 4 else set()

    val_mask = df[race_id_col].isin(val_races)
    train_mask = ~test_mask & ~val_mask

    return df[train_mask], df[val_mask], df[test_mask]


def walk_forward_folds(
    df: pd.DataFrame,
    season_col: str = "season",
    min_train_seasons: int = 3,
) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    """
    Expanding-window walk-forward cross-validation.

    Yields (train, test) pairs:
      fold 0: train=2018-2020, test=2021
      fold 1: train=2018-2021, test=2022
      ...
    """
    seasons = sorted(df[season_col].unique())
    folds = []

    for i in range(min_train_seasons, len(seasons)):
        train_seasons = set(seasons[:i])
        test_season = seasons[i]

        train_df = df[df[season_col].isin(train_seasons)]
        test_df = df[df[season_col] == test_season]

        if train_df.empty or test_df.empty:
            continue

        folds.append((train_df, test_df))

    return folds
