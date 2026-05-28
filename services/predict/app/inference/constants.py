"""
Inference-time constants duplicated from pipelines feature_engineering.py.

SOURCE OF TRUTH: services/pipelines/jobs/training/feature_engineering.py
These must stay in sync. test_feature_cols_match_training.py guards against drift.
Duplication is intentional — predict and pipelines run in separate containers.
"""

NAN_SENTINEL = -1

COMPOUND_MAP = {
    "SOFT": 0, "MEDIUM": 1, "HARD": 2,
    "INTERMEDIATE": 3, "WET": 4,
    "ULTRASOFT": 0, "SUPERSOFT": 0, "HYPERSOFT": 0,
    "SUPERHARD": 2,
}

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

# Compound dummies in alphabetical order — matches pd.get_dummies output from training.
LAPTIME_COMPOUND_DUMMIES = [
    "compound_HARD",
    "compound_HYPERSOFT",
    "compound_INTERMEDIATE",
    "compound_MEDIUM",
    "compound_SOFT",
    "compound_SUPERSOFT",
    "compound_ULTRASOFT",
    "compound_WET",
]

# Full feature list as seen by the trained laptime model (23 cols).
LAPTIME_FULL_FEATURE_COLS = LAPTIME_FEATURE_COLS + LAPTIME_COMPOUND_DUMMIES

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
