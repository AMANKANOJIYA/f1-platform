from __future__ import annotations

from pydantic import BaseModel


class RunDetail(BaseModel):
    run_id: str
    source: str
    status: str
    started_at_ms: int
    finished_at_ms: int | None
    rows_loaded: int | None
    error_message: str | None


class RunPage(BaseModel):
    items: list[RunDetail]
    total: int
    limit: int
    offset: int
