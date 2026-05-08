from __future__ import annotations

from pydantic import BaseModel


class SamplesColumns(BaseModel):
    """Columnar layout — one list per attribute rather than one object per sample.
    ~21k samples per driver per race; columnar is ~3x smaller as JSON than row-per-object."""
    x: list[int]
    y: list[int]
    status: list[int]


class DriverReplaySamples(BaseModel):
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


class ReplayDataResponse(BaseModel):
    race_id: str
    race_name: str
    circuit_id: str
    duration_ms: int             # max(sample_at_ms) - min(sample_at_ms)
    sample_interval_ms: int      # nominal 250 ms between GPS samples
    track: TrackLayout
    drivers: list[DriverReplaySamples]
