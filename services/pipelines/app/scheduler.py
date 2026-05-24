"""
APScheduler setup and job registry.

AsyncIOScheduler runs on the FastAPI event loop — no thread crossing needed,
so async jobs can await asyncpg calls directly.

Job IDs are the canonical names used by the API (/jobs/{job_id}).
"""

from __future__ import annotations

import time
import uuid

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from loguru import logger

from app import config

scheduler = AsyncIOScheduler(timezone=config.PIPELINES_TIMEZONE)

# Registry: job_id → human name + schedule description (for GET /jobs)
JOB_REGISTRY: dict[str, dict] = {
    "weekly_kaggle_refresh": {
        "name": "Weekly Kaggle Refresh",
        "schedule": "cron: mon 08:00 UTC",
    },
    "post_race_fastf1_ingestion": {
        "name": "Post-Race FastF1 Ingestion",
        "schedule": "cron: mon 10:00 UTC",
    },
    "backfill_fastf1_historical": {
        "name": "FastF1 Historical Backfill",
        "schedule": None,   # manual trigger only
    },
    "fastf1_positions_ingest": {
        "name": "FastF1 Positions Ingestion",
        "schedule": None,   # manual trigger only; params: {race_id} or {season}
    },
    "compute_features": {
        "name": "Compute Feature Store",
        "schedule": "cron: daily 03:00 UTC",
    },
    "train_laptime_model": {
        "name": "Train Lap-Time Model (Layer 1)",
        "schedule": None,   # manual trigger only
    },
    "train_racetime_model": {
        "name": "Train Race-Time Model (Layer 2)",
        "schedule": None,   # manual trigger only
    },
}


def register_jobs(pool) -> None:
    """Add all scheduled jobs. Called once at startup after pool is ready."""
    from jobs.ingestion import bootstrap_kaggle
    from jobs.ingestion import fastf1_session
    from jobs.base import ingestion_run

    async def _weekly_kaggle():
        # bootstrap_kaggle.run() manages its own ingestion_runs row internally —
        # no base.py context manager wrapper needed here.
        await bootstrap_kaggle.run(pool)

    async def _post_race_fastf1():
        run_id = f"fastf1_post_race_{_utcnow()}"
        async with ingestion_run(pool, "fastf1_lap_times", run_id) as ctx:
            race_id = await _latest_uningestd_race(pool)
            if race_id is None:
                logger.info("post_race_fastf1: no new race to ingest")
                ctx.rows_loaded = 0
                return
            total = await fastf1_session.ingest(race_id, pool)
            ctx.rows_loaded = total

    scheduler.add_job(
        _weekly_kaggle,
        trigger="cron",
        day_of_week="mon",
        hour=8,
        id="weekly_kaggle_refresh",
        misfire_grace_time=600,
        max_instances=1,
        replace_existing=True,
    )

    scheduler.add_job(
        _post_race_fastf1,
        trigger="cron",
        day_of_week="mon",
        hour=10,
        id="post_race_fastf1_ingestion",
        misfire_grace_time=600,
        max_instances=1,
        replace_existing=True,
    )

    # backfill_fastf1_historical: manual trigger only — not added to APScheduler.
    # It appears in GET /jobs via JOB_REGISTRY; POST /jobs/{id}/trigger handles it.

    # train_laptime_model and train_racetime_model: manual trigger only.

    from jobs.features import compute_features

    async def _compute_features():
        run_id = f"compute_features_{_utcnow()}"
        from jobs.base import ingestion_run
        async with ingestion_run(pool, "compute_features", run_id) as ctx:
            total = await compute_features.run(pool)
            ctx.rows_loaded = total

    scheduler.add_job(
        _compute_features,
        trigger="cron",
        hour=3,
        id="compute_features",
        misfire_grace_time=600,
        max_instances=1,
        replace_existing=True,
    )


async def _latest_uningestd_race(pool) -> str | None:
    """
    Returns the most recent race_id whose race_date <= today that has NOT yet
    been ingested by fastf1_lap_times, or None if already up-to-date.
    """
    import asyncpg  # local import avoids circular at module load

    async with pool.acquire() as conn:
        watermark_row = await conn.fetchrow(
            "SELECT last_ingested_race_id FROM pipelines.data_source_state WHERE source = 'fastf1_lap_times'"
        )
        last = watermark_row["last_ingested_race_id"] if watermark_row else None

        race_row = await conn.fetchrow(
            """
            SELECT race_id FROM stats.races
            WHERE race_date <= CURRENT_DATE
            ORDER BY race_date DESC
            LIMIT 1
            """
        )
        if race_row is None:
            return None
        latest = race_row["race_id"]
        return None if latest == last else latest


def _utcnow() -> str:
    import pandas as pd
    return pd.Timestamp.utcnow().strftime("%Y%m%dT%H%M%SZ")
