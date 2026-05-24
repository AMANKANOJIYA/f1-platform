"""
Run context managers for pipelines jobs.

ingestion_run  — wraps data-pipeline jobs (writes to pipelines.ingestion_runs)
training_run   — wraps ML training jobs  (writes to pipelines.training_runs)

Usage:
    async with ingestion_run(pool, "fastf1_lap_times", run_id) as ctx:
        total = await do_work(pool)
        ctx.rows_loaded = total

    async with training_run(pool, "train_laptime", run_id) as ctx:
        metrics = await train_model(pool)
        ctx.metrics = metrics
        ctx.output_version = "v20260522_120000"
        ctx.promoted = True
"""

from __future__ import annotations

import json
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import asyncpg
from loguru import logger


@dataclass
class RunContext:
    pool: asyncpg.Pool
    run_id: str
    rows_loaded: int = field(default=0)


@dataclass
class TrainingRunContext:
    pool: asyncpg.Pool
    run_id: str
    metrics: dict = field(default_factory=dict)
    output_version: str | None = field(default=None)
    promoted: bool = field(default=False)


@asynccontextmanager
async def ingestion_run(pool: asyncpg.Pool, source: str, run_id: str):
    started_ms = int(time.time() * 1000)
    log = logger.bind(run_id=run_id, source=source)

    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO pipelines.ingestion_runs
                (run_id, source, status, started_at_ms)
            VALUES ($1, $2, 'running', $3)
            ON CONFLICT (run_id) DO UPDATE SET
                status        = 'running',
                started_at_ms = EXCLUDED.started_at_ms,
                finished_at_ms = NULL,
                rows_loaded   = NULL,
                error_message = NULL
            """,
            run_id,
            source,
            started_ms,
        )

    log.info(f"ingestion_run started source={source}")
    ctx = RunContext(pool=pool, run_id=run_id)

    try:
        yield ctx

        finished_ms = int(time.time() * 1000)
        elapsed_s = (finished_ms - started_ms) / 1000
        async with pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE pipelines.ingestion_runs
                SET status         = 'success',
                    finished_at_ms = $2,
                    rows_loaded    = $3
                WHERE run_id = $1
                """,
                run_id,
                finished_ms,
                ctx.rows_loaded,
            )
        log.info(f"ingestion_run success rows={ctx.rows_loaded} elapsed={elapsed_s:.1f}s")

    except Exception as exc:
        finished_ms = int(time.time() * 1000)
        error_msg = str(exc)[:2000]
        log.error(f"ingestion_run failed: {error_msg}")
        try:
            async with pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE pipelines.ingestion_runs
                    SET status         = 'failed',
                        finished_at_ms = $2,
                        error_message  = $3
                    WHERE run_id = $1
                    """,
                    run_id,
                    finished_ms,
                    error_msg,
                )
        except Exception:
            log.exception("failed to write failure status to ingestion_runs")
        raise


@asynccontextmanager
async def training_run(pool: asyncpg.Pool, job_name: str, run_id: str):
    started_ms = int(time.time() * 1000)
    log = logger.bind(run_id=run_id, job_name=job_name)

    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO pipelines.training_runs
                (run_id, job_name, status, started_at_ms)
            VALUES ($1, $2, 'running', $3)
            ON CONFLICT (run_id) DO UPDATE SET
                status        = 'running',
                started_at_ms = EXCLUDED.started_at_ms,
                completed_at_ms = NULL,
                metrics_json  = NULL,
                error_message = NULL,
                output_version = NULL,
                promoted      = FALSE
            """,
            run_id,
            job_name,
            started_ms,
        )

    log.info(f"training_run started job_name={job_name}")
    ctx = TrainingRunContext(pool=pool, run_id=run_id)

    try:
        yield ctx

        completed_ms = int(time.time() * 1000)
        elapsed_s = (completed_ms - started_ms) / 1000
        metrics_json = json.dumps(ctx.metrics) if ctx.metrics else None
        async with pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE pipelines.training_runs
                SET status          = 'success',
                    completed_at_ms = $2,
                    metrics_json    = $3::jsonb,
                    output_version  = $4,
                    promoted        = $5
                WHERE run_id = $1
                """,
                run_id,
                completed_ms,
                metrics_json,
                ctx.output_version,
                ctx.promoted,
            )
        log.info(
            f"training_run success version={ctx.output_version} "
            f"promoted={ctx.promoted} elapsed={elapsed_s:.1f}s"
        )

    except Exception as exc:
        completed_ms = int(time.time() * 1000)
        error_msg = str(exc)[:2000]
        log.error(f"training_run failed: {error_msg}")
        try:
            async with pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE pipelines.training_runs
                    SET status          = 'failed',
                        completed_at_ms = $2,
                        error_message   = $3
                    WHERE run_id = $1
                    """,
                    run_id,
                    completed_ms,
                    error_msg,
                )
        except Exception:
            log.exception("failed to write failure status to training_runs")
        raise
