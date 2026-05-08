"""
Ingestion run context manager — wraps every job with pipelines.ingestion_runs
bookkeeping so jobs don't repeat the try/except/finally boilerplate.

Usage:
    async with ingestion_run(pool, "fastf1_lap_times", run_id) as ctx:
        total = await do_work(pool)
        ctx.rows_loaded = total
    # On exit: status='success', rows_loaded=ctx.rows_loaded written to DB.
    # On exception: status='failed', error_message written, exception re-raised.
"""

from __future__ import annotations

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
