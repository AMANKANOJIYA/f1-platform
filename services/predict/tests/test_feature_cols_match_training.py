"""
Constant drift guard.

SOURCE OF TRUTH: services/pipelines/jobs/training/feature_engineering.py
These hardcoded lists are the expected values. If inference/constants.py
drifts from them, this test fails, alerting that the two must be re-synced.
"""

from app.inference.constants import (
    COMPOUND_MAP,
    LAPTIME_COMPOUND_DUMMIES,
    LAPTIME_FEATURE_COLS,
    LAPTIME_FULL_FEATURE_COLS,
    NAN_SENTINEL,
    PIT_STOP_HEURISTIC,
    RACETIME_FEATURE_COLS,
)


EXPECTED_LAPTIME_FEATURE_COLS = [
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

EXPECTED_LAPTIME_COMPOUND_DUMMIES = [
    "compound_HARD",
    "compound_HYPERSOFT",
    "compound_INTERMEDIATE",
    "compound_MEDIUM",
    "compound_SOFT",
    "compound_SUPERSOFT",
    "compound_ULTRASOFT",
    "compound_WET",
]

EXPECTED_LAPTIME_FULL = EXPECTED_LAPTIME_FEATURE_COLS + EXPECTED_LAPTIME_COMPOUND_DUMMIES

EXPECTED_RACETIME_FEATURE_COLS = [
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

EXPECTED_COMPOUND_MAP = {
    "SOFT": 0, "MEDIUM": 1, "HARD": 2,
    "INTERMEDIATE": 3, "WET": 4,
    "ULTRASOFT": 0, "SUPERSOFT": 0, "HYPERSOFT": 0,
    "SUPERHARD": 2,
}

EXPECTED_NAN_SENTINEL = -1


def test_laptime_feature_cols_match():
    assert LAPTIME_FEATURE_COLS == EXPECTED_LAPTIME_FEATURE_COLS, (
        f"LAPTIME_FEATURE_COLS drifted from training.\n"
        f"Expected: {EXPECTED_LAPTIME_FEATURE_COLS}\n"
        f"Got:      {LAPTIME_FEATURE_COLS}"
    )


def test_laptime_compound_dummies_match():
    assert LAPTIME_COMPOUND_DUMMIES == EXPECTED_LAPTIME_COMPOUND_DUMMIES, (
        f"LAPTIME_COMPOUND_DUMMIES drifted from training.\n"
        f"Expected: {EXPECTED_LAPTIME_COMPOUND_DUMMIES}\n"
        f"Got:      {LAPTIME_COMPOUND_DUMMIES}"
    )


def test_laptime_full_feature_cols_match():
    assert LAPTIME_FULL_FEATURE_COLS == EXPECTED_LAPTIME_FULL, (
        f"LAPTIME_FULL_FEATURE_COLS drifted from training.\n"
        f"Expected: {EXPECTED_LAPTIME_FULL}\n"
        f"Got:      {LAPTIME_FULL_FEATURE_COLS}"
    )


def test_racetime_feature_cols_match():
    assert RACETIME_FEATURE_COLS == EXPECTED_RACETIME_FEATURE_COLS, (
        f"RACETIME_FEATURE_COLS drifted from training.\n"
        f"Expected: {EXPECTED_RACETIME_FEATURE_COLS}\n"
        f"Got:      {RACETIME_FEATURE_COLS}"
    )


def test_compound_map_match():
    assert COMPOUND_MAP == EXPECTED_COMPOUND_MAP, (
        f"COMPOUND_MAP drifted from training.\n"
        f"Expected: {EXPECTED_COMPOUND_MAP}\n"
        f"Got:      {COMPOUND_MAP}"
    )


def test_nan_sentinel_match():
    assert NAN_SENTINEL == EXPECTED_NAN_SENTINEL


def test_pit_stop_heuristic_has_expected_circuits():
    expected_circuits = {
        "monaco", "singapore", "hungaroring", "zandvoort", "albert_park",
        "spa", "silverstone", "monza", "jeddah", "bahrain", "suzuka",
        "interlagos", "red_bull_ring", "yas_marina", "losail", "americas",
        "rodriguez", "villeneuve", "baku", "shanghai", "miami", "vegas",
        "imola", "catalunya",
    }
    assert set(PIT_STOP_HEURISTIC.keys()) == expected_circuits
