from __future__ import annotations

import sys
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from loguru import logger


from . import cache, config, db
from .api import drivers, races
from .reference import status_codes as sc



@asynccontextmanager
async def lifespan(app: FastAPI):
    # ------------------------------------------------------------------
    # Startup
    # ------------------------------------------------------------------
    logger.remove()
    # JSON sink — every log line is a single JSON object on stderr.
    logger.add(sys.stderr, serialize=True, level="INFO")

    logger.info("stats-service starting up")

    await db.init_pool()
    await cache.init_redis()

    # status_codes loaded into memory once — no per-request join.
    await sc.load_status_codes(db._pool)

    # current_season computed once; routes compare season against it to pick TTL.
    async with db._pool.acquire() as conn:
        row = await conn.fetchrow("SELECT MAX(season) AS s FROM stats.seasons")
        db.current_season = row["s"]

    logger.info(f"startup complete current_season={db.current_season}")

    yield

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------
    logger.info("stats-service shutting down")
    await cache.close_redis()
    await db.close_pool()


app = FastAPI(
    title="F1 Stats Service",
    description="Read-only historical F1 data API",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(drivers.router)
app.include_router(races.router)

# ---------------------------------------------------------------------------
# Request logging middleware
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Global exception handler — 500 + log traceback, no stack trace to client
# ---------------------------------------------------------------------------

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "unknown")
    logger.bind(request_id=request_id).exception("unhandled exception")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": request_id},
    )


# GZipMiddleware is added before CORS (inner layer) so response compression
# happens first; CORS headers are then applied to the already-compressed response.
# minimum_size=1000 skips tiny responses (errors, health checks) where gzip
# overhead exceeds savings.
app.add_middleware(GZipMiddleware, minimum_size=1000)

# CORSMiddleware must be added last so it wraps the entire stack and handles
# OPTIONS preflight requests before anything else touches them.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
