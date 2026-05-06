from __future__ import annotations

from datetime import date

from pydantic import BaseModel

from .result import DriverResultItem  # no circular — result.py imports nothing from here


class DriverSummary(BaseModel):
    driver_id: str
    forename: str
    surname: str
    nationality: str | None = None
    code: str | None = None
    permanent_number: int | None = None
    url: str | None = None


class DriverDetail(DriverSummary):
    dob: date | None = None


class DriversListResponse(BaseModel):
    items: list[DriverSummary]
    limit: int
    offset: int
    total: int


class DriverResultsResponse(BaseModel):
    driver_id: str
    results: list[DriverResultItem]
