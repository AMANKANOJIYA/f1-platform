from __future__ import annotations

import uuid
from typing import Annotated

import asyncpg
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from loguru import logger
from pydantic import BaseModel

from app.db import get_db
from app.models.job import JobDetail, JobSummary, RunSummary, TriggerResponse
from app.scheduler import JOB_REGISTRY, scheduler

router = APIRouter(prefix="/jobs", tags=["jobs"])


class TriggerBody(BaseModel):
    params: dict = {}


def _job_summary(job_id: str, last_run: asyncpg.Record | None) -> JobSummary:
    meta = JOB_REGISTRY[job_id]
    apscheduler_job = scheduler.get_job(job_id)
    next_run = None
    if apscheduler_job and apscheduler_job.next_run_time:
        next_run = apscheduler_job.next_run_time

    return JobSummary(
        job_id=job_id,
        name=meta["name"],
        schedule=meta["schedule"],
        next_run_at=next_run,
        last_run_status=last_run["status"] if last_run else None,
    )


_TRAINING_JOB_NAMES = {
    "train_laptime_model": "train_laptime",
    "train_racetime_model": "train_racetime",
}

_INGESTION_SOURCE_MAP = {
    "weekly_kaggle_refresh": "kaggle_bootstrap",
    "post_race_fastf1_ingestion": "fastf1_lap_times",
    "backfill_fastf1_historical": "fastf1_lap_times",
    "fastf1_positions_ingest": "fastf1_positions",
    "compute_features": "compute_features",
}


async def _last_run(conn: asyncpg.Connection, source: str) -> asyncpg.Record | None:
    if source in _TRAINING_JOB_NAMES:
        return await conn.fetchrow(
            "SELECT status FROM pipelines.training_runs WHERE job_name = $1 ORDER BY started_at_ms DESC LIMIT 1",
            _TRAINING_JOB_NAMES[source],
        )
    src = _INGESTION_SOURCE_MAP.get(source)
    if src is None:
        return None
    return await conn.fetchrow(
        "SELECT status FROM pipelines.ingestion_runs WHERE source = $1 ORDER BY started_at_ms DESC LIMIT 1",
        src,
    )


@router.get("", response_model=list[JobSummary])
async def list_jobs(conn: Annotated[asyncpg.Connection, Depends(get_db)]):
    result = []
    for job_id in JOB_REGISTRY:
        lr = await _last_run(conn, job_id)
        result.append(_job_summary(job_id, lr))
    return result


@router.get("/{job_id}", response_model=JobDetail)
async def get_job(job_id: str, conn: Annotated[asyncpg.Connection, Depends(get_db)]):
    if job_id not in JOB_REGISTRY:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")

    lr = await _last_run(conn, job_id)
    summary = _job_summary(job_id, lr)

    if job_id in _TRAINING_JOB_NAMES:
        job_name = _TRAINING_JOB_NAMES[job_id]
        rows = await conn.fetch(
            """
            SELECT run_id, job_name AS source, status, started_at_ms,
                   completed_at_ms AS finished_at_ms,
                   NULL::integer AS rows_loaded, error_message
            FROM pipelines.training_runs
            WHERE job_name = $1
            ORDER BY started_at_ms DESC
            LIMIT 10
            """,
            job_name,
        )
    else:
        src = _INGESTION_SOURCE_MAP.get(job_id, job_id)
        rows = await conn.fetch(
            """
            SELECT run_id, source, status, started_at_ms, finished_at_ms,
                   rows_loaded, error_message
            FROM pipelines.ingestion_runs
            WHERE source = $1
            ORDER BY started_at_ms DESC
            LIMIT 10
            """,
            src,
        )

    return JobDetail(
        **summary.model_dump(),
        recent_runs=[RunSummary(**dict(r)) for r in rows],
    )


@router.post("/{job_id}/trigger", response_model=TriggerResponse, status_code=202)
async def trigger_job(
    job_id: str,
    body: TriggerBody,
    background_tasks: BackgroundTasks,
    conn: Annotated[asyncpg.Connection, Depends(get_db)],
):
    if job_id not in JOB_REGISTRY:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")

    run_id = f"{job_id}_{uuid.uuid4().hex[:8]}"

    from app import db as db_module
    from jobs.base import ingestion_run
    from jobs.ingestion import bootstrap_kaggle, fastf1_positions, fastf1_session

    pool = db_module._pool

    async def _run_weekly_kaggle():
        # bootstrap_kaggle.run() manages its own ingestion_runs row internally.
        await bootstrap_kaggle.run(pool)

    async def _run_fastf1(race_id: str):
        async with ingestion_run(pool, "fastf1_lap_times", run_id) as ctx:
            total = await fastf1_session.ingest(race_id, pool)
            ctx.rows_loaded = total

    async def _run_backfill(season: int):
        async with ingestion_run(pool, "fastf1_lap_times", run_id) as ctx:
            async with pool.acquire() as _conn:
                rows = await _conn.fetch(
                    "SELECT race_id FROM stats.races WHERE season = $1 ORDER BY round", season
                )
            total = 0
            for row in rows:
                try:
                    total += await fastf1_session.ingest(row["race_id"], pool)
                except Exception as exc:
                    logger.warning(f"backfill: skipping {row['race_id']}: {exc}")
            ctx.rows_loaded = total

    # Pass the coroutine function (not asyncio.create_task) — Starlette's
    # BackgroundTasks awaits async functions directly on the event loop.
    if job_id == "weekly_kaggle_refresh":
        background_tasks.add_task(_run_weekly_kaggle)

    elif job_id == "post_race_fastf1_ingestion":
        race_id = body.params.get("race_id")
        if not race_id:
            raise HTTPException(status_code=422, detail="params.race_id is required for this job")
        background_tasks.add_task(_run_fastf1, race_id)

    elif job_id == "backfill_fastf1_historical":
        season = body.params.get("season")
        if not season:
            raise HTTPException(status_code=422, detail="params.season is required for this job")
        background_tasks.add_task(_run_backfill, int(season))

    elif job_id == "fastf1_positions_ingest":
        race_id = body.params.get("race_id")
        season = body.params.get("season")

        if race_id:
            async def _run_positions_race(r_id: str):
                async with ingestion_run(pool, "fastf1_positions", run_id) as ctx:
                    total = await fastf1_positions.ingest(r_id, pool)
                    ctx.rows_loaded = total

            background_tasks.add_task(_run_positions_race, race_id)

        elif season:
            async def _run_positions_season(ssn: int):
                import asyncio as _aio
                async with ingestion_run(pool, "fastf1_positions", run_id) as ctx:
                    async with pool.acquire() as _conn:
                        rows = await _conn.fetch(
                            "SELECT race_id FROM stats.races WHERE season = $1 ORDER BY round",
                            ssn,
                        )
                    total = 0
                    for row in rows:
                        try:
                            total += await fastf1_positions.ingest(row["race_id"], pool)
                        except Exception as exc:
                            logger.warning(
                                f"positions backfill: skipping {row['race_id']}: {exc}"
                            )
                        await _aio.sleep(2)  # polite delay between races
                    ctx.rows_loaded = total

            background_tasks.add_task(_run_positions_season, int(season))

        else:
            raise HTTPException(
                status_code=422,
                detail="params.race_id or params.season is required for this job",
            )

    elif job_id == "compute_features":
        async def _run_compute_features():
            from jobs.features import compute_features
            async with ingestion_run(pool, "compute_features", run_id) as ctx:
                total = await compute_features.run(pool)
                ctx.rows_loaded = total

        background_tasks.add_task(_run_compute_features)

    elif job_id == "train_laptime_model":
        wf = bool(body.params.get("walk_forward", False))

        async def _run_train_laptime(walk_forward: bool):
            from jobs.training import train_laptime
            await train_laptime.run(pool, walk_forward=walk_forward)

        background_tasks.add_task(_run_train_laptime, wf)

    elif job_id == "train_racetime_model":
        wf = bool(body.params.get("walk_forward", False))

        async def _run_train_racetime(walk_forward: bool):
            from jobs.training import train_racetime
            await train_racetime.run(pool, walk_forward=walk_forward)

        background_tasks.add_task(_run_train_racetime, wf)

    return TriggerResponse(run_id=run_id, job_id=job_id)
