from __future__ import annotations

import sys
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

from . import cache, config, db, minio_client
from .api import health, models, predictions
from .model_loader import ModelLoader


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.remove()
    logger.add(sys.stderr, serialize=True, level=config.LOG_LEVEL)

    logger.info("predict-service starting up")

    await db.init_pool()
    await cache.init_redis()
    minio_client.init_minio()

    loader = ModelLoader(
        pool=db._pool,
        poll_interval=config.MODEL_POLL_INTERVAL_SECONDS,
    )
    loader.start()
    app.state.model_loader = loader

    logger.info("startup complete")

    yield

    logger.info("predict-service shutting down")
    await loader.stop()
    minio_client.close_minio()
    await cache.close_redis()
    await db.close_pool()


app = FastAPI(
    title="F1 Predict Service",
    description="ML model serving and prediction API",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(models.router)
app.include_router(predictions.router)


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


app.add_middleware(GZipMiddleware, minimum_size=1000)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^http://localhost:\d+$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
