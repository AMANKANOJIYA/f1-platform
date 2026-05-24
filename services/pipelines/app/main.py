from __future__ import annotations

import sys
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

from app import config, db
from app.api import jobs, runs
from app.scheduler import register_jobs, scheduler
from jobs.shared import driver_code_map, fastf1_client, minio_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ------------------------------------------------------------------
    # Startup
    # ------------------------------------------------------------------
    logger.remove()
    logger.add(sys.stderr, serialize=True, level="INFO")

    logger.info("pipelines-service starting up")

    await db.init_pool()
    fastf1_client.enable_cache(config.FASTF1_CACHE_DIR)
    await driver_code_map.load(db._pool)
    minio_client.init_minio()

    register_jobs(db._pool)
    scheduler.start()

    logger.info("pipelines-service startup complete")

    yield

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------
    logger.info("pipelines-service shutting down")
    scheduler.shutdown(wait=False)
    minio_client.close_minio()
    await db.close_pool()


app = FastAPI(
    title="F1 Pipelines Service",
    description="Scheduled ingestion jobs + job management API",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(jobs.router)
app.include_router(runs.router)


@app.middleware("http")
async def log_requests(request: Request, call_next) -> Response:
    request_id = str(uuid.uuid4())[:8]
    request.state.request_id = request_id
    start = time.perf_counter()

    response = await call_next(request)

    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    logger.bind(
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        latency_ms=latency_ms,
        request_id=request_id,
    ).info("request")

    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "unknown")
    logger.bind(request_id=request_id).exception("unhandled exception")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": request_id},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
