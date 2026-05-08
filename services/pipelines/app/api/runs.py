from __future__ import annotations

from typing import Annotated

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query

from app.db import get_db
from app.models.run import RunDetail, RunPage

router = APIRouter(prefix="/runs", tags=["runs"])

_VALID_STATUSES = {"running", "success", "failed"}


@router.get("", response_model=RunPage)
async def list_runs(
    conn: Annotated[asyncpg.Connection, Depends(get_db)],
    status: str | None = Query(None),
    source: str | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    if status is not None and status not in _VALID_STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {_VALID_STATUSES}")

    filters: list[str] = []
    params: list = []
    i = 1

    if status:
        filters.append(f"status = ${i}")
        params.append(status)
        i += 1
    if source:
        filters.append(f"source = ${i}")
        params.append(source)
        i += 1

    where = ("WHERE " + " AND ".join(filters)) if filters else ""

    total_row = await conn.fetchrow(
        f"SELECT COUNT(*) AS n FROM pipelines.ingestion_runs {where}", *params
    )
    total = total_row["n"]

    rows = await conn.fetch(
        f"""
        SELECT run_id, source, status, started_at_ms, finished_at_ms,
               rows_loaded, error_message
        FROM pipelines.ingestion_runs
        {where}
        ORDER BY started_at_ms DESC
        LIMIT ${i} OFFSET ${i + 1}
        """,
        *params,
        limit,
        offset,
    )

    return RunPage(
        items=[RunDetail(**dict(r)) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{run_id}", response_model=RunDetail)
async def get_run(run_id: str, conn: Annotated[asyncpg.Connection, Depends(get_db)]):
    row = await conn.fetchrow(
        """
        SELECT run_id, source, status, started_at_ms, finished_at_ms,
               rows_loaded, error_message
        FROM pipelines.ingestion_runs
        WHERE run_id = $1
        """,
        run_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    return RunDetail(**dict(row))
