from __future__ import annotations

from datetime import date

from pydantic import BaseModel

from .result import RaceResultItem  # no circular — result.py imports nothing from here


class RaceSummary(BaseModel):
    race_id: str
    season: int
    round: int
    name: str
    race_date: date | None = None
    circuit_id: str
    circuit_name: str
    circuit_country: str | None = None


class RaceDetail(RaceSummary):
    results: list[RaceResultItem]
