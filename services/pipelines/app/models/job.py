from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class JobSummary(BaseModel):
    job_id: str
    name: str
    schedule: str | None          # cron expression or None for manual-only
    next_run_at: datetime | None
    last_run_status: str | None   # 'success' | 'failed' | 'running' | None


class RunSummary(BaseModel):
    run_id: str
    source: str
    status: str
    started_at_ms: int
    finished_at_ms: int | None
    rows_loaded: int | None
    error_message: str | None


class JobDetail(JobSummary):
    recent_runs: list[RunSummary]


class TriggerResponse(BaseModel):
    run_id: str
    job_id: str
    message: str = "Job triggered"
