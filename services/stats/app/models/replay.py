from __future__ import annotations

from pydantic import BaseModel


class SamplesColumns(BaseModel):
    """Columnar layout — one list per attribute rather than one object per sample.
    ~21k samples per driver per race; columnar is ~3x smaller as JSON than row-per-object."""
    x: list[int]
    y: list[int]
    status: list[int]


class DriverReplaySamples(BaseModel):
    """Kept for backward-compat imports; production response uses DriverReplayExtended."""
    driver_id: str
    code: str | None = None
    forename: str
    surname: str
    team_id: str | None = None
    team_color: str | None = None  # nullable — looked up from frontend team-colors map
    samples: SamplesColumns


class TrackLayout(BaseModel):
    centerline: list[list[int]]  # [[x_dm, y_dm], ...] after Douglas-Peucker
    bounding_box: dict           # {min_x, max_x, min_y, max_y} in decimeters


class StartFinish(BaseModel):
    """Start/finish line location and direction derived from race leader's first GPS sample.

    The frontend uses this to:
      1. Draw the start/finish line marker on the track canvas.
      2. Compute grid slot positions (one slot every ~8 m back along -heading vector).
    """
    x_dm: int
    y_dm: int
    heading_dx: float   # unit vector — direction car is moving at s/f line
    heading_dy: float


class LapData(BaseModel):
    """Per-lap data for one driver.  All timing in integer milliseconds."""
    lap_number: int
    lap_time_ms: int | None = None
    compound: str | None = None          # "SOFT" | "MEDIUM" | "HARD" | "INTERMEDIATE" | "WET"
    tire_life: int | None = None         # laps on current tyre set
    sector1_ms: int | None = None
    sector2_ms: int | None = None
    sector3_ms: int | None = None
    is_personal_best: bool = False
    gap_to_leader_at_end_ms: int | None = None  # null for race leader; null if DNF before this lap


class DriverReplayExtended(BaseModel):
    """Driver entry in the replay response — GPS samples + result + lap-by-lap data."""
    driver_id: str
    code: str | None = None
    forename: str
    surname: str
    team_id: str | None = None
    team_color: str | None = None        # always null server-side; resolved client-side

    # GPS position samples (columnar)
    samples: SamplesColumns

    # Race result
    grid_position: int | None = None     # 1-20; null = pit-lane start (grid=0 in DB)
    final_position: int | None = None    # null for DNF/DSQ/etc.
    final_status: str = ""               # "Finished" | "+1 Lap" | "Engine" | "Accident" etc.
    final_points: float = 0.0            # 0.5 possible in half-points races
    fastest_lap_rank: int | None = None  # 1 = race fastest; null if no fastest lap recorded

    # Lap-by-lap telemetry + timing gaps
    laps: list[LapData] = []


class ReplayDataResponse(BaseModel):
    race_id: str
    race_name: str
    circuit_id: str
    duration_ms: int             # max(sample_at_ms) - min(sample_at_ms)
    sample_interval_ms: int      # nominal 250 ms between GPS samples
    track: TrackLayout
    start_finish: StartFinish | None = None  # null only if no position data for leader
    drivers: list[DriverReplayExtended]
