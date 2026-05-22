from __future__ import annotations

import time

from fastapi import APIRouter, Request

from .. import cache, db, minio_client

router = APIRouter()


@router.get("/health")
async def health(request: Request):
    checks: dict[str, str] = {}

    try:
        async with db._pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        checks["postgres"] = "ok"
    except Exception:
        checks["postgres"] = "error"

    try:
        await cache._redis.ping()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "error"

    if await minio_client.check_health():
        checks["minio"] = "ok"
    else:
        checks["minio"] = "error"

    loader = request.app.state.model_loader
    loaded_models = loader.get_current_versions() if loader else {}

    all_ok = all(v == "ok" for v in checks.values())

    return {
        "status": "ok" if all_ok else "degraded",
        "timestamp_ms": int(time.time() * 1000),
        "services": checks,
        "loaded_models": loaded_models,
    }
