"""
Model evaluation — metrics computation and sanity checks.

Sanity checks block promotion regardless of MAPE.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    mask = y_true > 0
    y_t = y_true[mask]
    y_p = y_pred[mask]

    mape = float(np.mean(np.abs((y_t - y_p) / y_t))) if len(y_t) > 0 else 999.0

    return {
        "mae_ms": float(mean_absolute_error(y_true, y_pred)),
        "rmse_ms": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "r2": float(r2_score(y_true, y_pred)) if len(y_true) > 1 else 0.0,
        "mape": mape,
        "n_samples": int(len(y_true)),
    }


def compute_segment_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    mask: np.ndarray,
    label: str,
) -> dict:
    y_t = y_true[mask]
    y_p = y_pred[mask]
    if len(y_t) == 0:
        return {}
    mape = float(np.mean(np.abs((y_t - y_p) / y_t)))
    return {f"{label}_mape": mape, f"{label}_n": int(len(y_t))}


@dataclass
class SanityResult:
    passed: bool
    reason: str


def run_sanity_checks_laptime(
    model, feature_cols: list[str], *, residual_model: bool = False
) -> SanityResult:
    """
    Synthetic-input checks for lap-time model.
    Verifies directional correctness, not exact values.
    When residual_model=True, reconstructs absolute times before range checks.
    """
    try:
        base = _make_laptime_input(feature_cols)
        baseline_ms = 85000.0

        soft_pred = model.predict(_set_feature(base, feature_cols, "compound_SOFT", 1))[0]
        hard_pred = model.predict(_set_feature(base, feature_cols, "compound_HARD", 1))[0]

        soft_time = soft_pred + baseline_ms if residual_model else soft_pred
        hard_time = hard_pred + baseline_ms if residual_model else hard_pred

        if hard_time < soft_time * 0.95:
            return SanityResult(False, f"hard ({hard_time:.0f}) faster than soft ({soft_time:.0f})")

        dry_pred = model.predict(_set_feature(base, feature_cols, "is_dry", 1))[0]
        wet_pred = model.predict(_set_feature(base, feature_cols, "is_dry", 0))[0]

        dry_time = dry_pred + baseline_ms if residual_model else dry_pred
        wet_time = wet_pred + baseline_ms if residual_model else wet_pred

        if wet_time < dry_time * 0.95:
            return SanityResult(False, f"wet ({wet_time:.0f}) faster than dry ({dry_time:.0f})")

        if not (40000 < soft_time < 200000):
            return SanityResult(False, f"soft lap time out of range: {soft_time:.0f}ms")

        return SanityResult(True, "all checks passed")
    except Exception as e:
        return SanityResult(False, f"sanity check error: {e}")


def run_sanity_checks_racetime(
    model, feature_cols: list[str], *, residual_model: bool = False
) -> SanityResult:
    """
    Synthetic-input checks for race-time model.
    Checks: pole < P10 directional, range [1h, 2h20m], more laps → longer race.
    When residual_model=True, reconstructs absolute times before range checks.
    Baseline = avg_lap_ms × expected_total_laps from synthetic defaults.
    """
    try:
        base = _make_racetime_input(feature_cols)
        # Synthetic baseline for residual reconstruction
        synthetic_avg_lap_ms = 90000.0
        synthetic_total_laps = 55.0
        baseline_ms = synthetic_avg_lap_ms * synthetic_total_laps  # 4,950,000 ms

        pole_pred = model.predict(
            _set_feature(base, feature_cols, "starting_grid_position", 1)
        )[0]
        p10_pred = model.predict(
            _set_feature(base, feature_cols, "starting_grid_position", 10)
        )[0]

        pole_time = pole_pred + baseline_ms if residual_model else pole_pred
        p10_time = p10_pred + baseline_ms if residual_model else p10_pred

        if p10_time < pole_time * 0.95:
            return SanityResult(False, f"P10 ({p10_time:.0f}) faster than pole ({pole_time:.0f})")

        if not (3600000 < pole_time < 8400000):
            return SanityResult(False, f"race time out of range: {pole_time:.0f}ms (expect 1h-2h20m)")

        # 70-vs-60 lap check: reconstruct absolute for each lap count
        base_60 = _set_feature(base, feature_cols, "expected_total_laps", 60)
        base_70 = _set_feature(base, feature_cols, "expected_total_laps", 70)

        pred_60_raw = model.predict(base_60)[0]
        pred_70_raw = model.predict(base_70)[0]

        if residual_model:
            # Each lap count has its own baseline
            baseline_60 = synthetic_avg_lap_ms * 60.0
            baseline_70 = synthetic_avg_lap_ms * 70.0
            pred_60 = pred_60_raw + baseline_60
            pred_70 = pred_70_raw + baseline_70
        else:
            pred_60 = pred_60_raw
            pred_70 = pred_70_raw

        lap_diff = pred_70 - pred_60
        if lap_diff < 600000:
            return SanityResult(
                False,
                f"70-lap prediction ({pred_70:.0f}) minus 60-lap ({pred_60:.0f}) = "
                f"{lap_diff:.0f}ms, expected >600000ms (10 extra laps × ~90s)",
            )

        return SanityResult(True, "all checks passed")
    except Exception as e:
        return SanityResult(False, f"sanity check error: {e}")


def _make_laptime_input(feature_cols: list[str]) -> np.ndarray:
    """Create a baseline synthetic input vector for lap-time model."""
    row = np.full((1, len(feature_cols)), -1.0)
    defaults = {
        "tire_age_laps": 5,
        "is_dry": 1,
        "driver_career_age_years": 30,
        "circuit_median_lap_dry_ms": 85000,
        "circuit_fastest_lap_ms": 80000,
        "circuit_races_count": 5,
        "field_median_lap_this_season_ms": 86000,
        "field_p10_lap_this_season_ms": 83000,
        "lap_number": 20,
        "air_temp_c": 25,
        "track_temp_c": 40,
        "is_first_lap": 0,
        "season": 2025,
        "tire_deg_baseline_ms": 50,
        "compound_SOFT": 1,
        "compound_MEDIUM": 0,
        "compound_HARD": 0,
        "compound_INTERMEDIATE": 0,
        "compound_WET": 0,
    }
    for col, val in defaults.items():
        if col in feature_cols:
            row[0, feature_cols.index(col)] = val
    return row


def _make_racetime_input(feature_cols: list[str]) -> np.ndarray:
    row = np.full((1, len(feature_cols)), -1.0)
    defaults = {
        "starting_grid_position": 1,
        "qualifying_time_gap_to_pole_ms": 0,
        "is_dry": 1,
        "forecast_temp_c": 25,
        "recent_3_race_avg_position": 3.0,
        "recent_3_race_finish_rate": 1.0,
        "championship_position": 1,
        "expected_total_laps": 55,
        "avg_lap_ms": 90000,
        "expected_pit_stop_count": 2,
        "driver_career_age_years": 28,
        "circuit_median_lap_dry_ms": 85000,
    }
    for col, val in defaults.items():
        if col in feature_cols:
            row[0, feature_cols.index(col)] = val
    return row


def _set_feature(
    base: np.ndarray, feature_cols: list[str], name: str, value: float
) -> np.ndarray:
    row = base.copy()
    if name in feature_cols:
        row[0, feature_cols.index(name)] = value
    return row
