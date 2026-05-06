from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class DriverResultItem(BaseModel):
    """One race entry in a driver's career results list."""

    race_id: str
    season: int
    round: int
    race_name: str
    race_date: date | None = None
    circuit_id: str
    circuit_name: str
    team_id: str
    team_name: str
    grid: int
    position: int | None = None
    position_text: str
    laps_completed: int
    points: float
    status_text: str
    fastest_lap_time_text: str | None = None
    fastest_lap_time_ms: int | None = None


class RaceResultItem(BaseModel):
    """One driver entry in a race's results list."""

    driver_id: str
    forename: str
    surname: str
    team_id: str
    team_name: str
    grid: int
    position: int | None = None
    position_text: str
    position_order: int
    laps_completed: int
    points: float
    status_text: str
    fastest_lap_time_text: str | None = None
