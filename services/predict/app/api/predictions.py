from __future__ import annotations

import re
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

import asyncpg
import numpy as np

from .. import cache, db
from ..inference.composition import predict_full_race
from ..inference.constants import NAN_SENTINEL
from ..inference.features import (
    build_laptime_features_batch,
    get_laptime_baseline,
)

router = APIRouter(prefix="/predict", tags=["predictions"])

CACHE_TTL = 900  # 15 minutes
_RACE_ID_RE = re.compile(r"^\d{4}_\d{2}$")


def _get_models(request: Request):
    loader = request.app.state.model_loader
    laptime = loader.get_model("laptime")
    racetime = loader.get_model("racetime")
    versions = loader.get_current_versions()
    return laptime, racetime, versions


@router.get("/race/{race_id}/full")
async def predict_race_full(race_id: str, request: Request):
    if not _RACE_ID_RE.match(race_id):
        raise HTTPException(400, f"Invalid race_id format: {race_id}. Expected YYYY_RR.")

    laptime, racetime, versions = _get_models(request)
    if laptime is None or racetime is None:
        raise HTTPException(503, "Models not loaded yet. Try again shortly.")

    lt_v = versions.get("laptime", "unknown")
    rt_v = versions.get("racetime", "unknown")
    cache_key = f"predict:race:{race_id}:full:laptime:{lt_v}:racetime:{rt_v}"

    async def compute():
        result = await predict_full_race(
            db._pool, race_id,
            laptime, racetime,
            lt_v, rt_v,
        )
        if result is None:
            return None
        return result

    result = await cache.cached_or_compute(cache_key, CACHE_TTL, compute)

    if result is None:
        raise HTTPException(404, f"Race {race_id} not found or insufficient data to predict.")

    return result


@router.get("/race/{race_id}/winner")
async def predict_race_winner(race_id: str, request: Request):
    full = await predict_race_full(race_id, request)
    return {"race_id": race_id, "winner": full["winner"]}


@router.get("/race/{race_id}/podium")
async def predict_race_podium(race_id: str, request: Request):
    full = await predict_race_full(race_id, request)
    return {"race_id": race_id, "podium": full["podium"]}


class LaptimePredictRequest(BaseModel):
    driver_id: str
    circuit_id: str
    compound: str = "MEDIUM"
    tire_age_laps: int = 1
    lap_number: int = 1
    is_dry: bool = True
    air_temp_c: float = 25.0
    track_temp_c: float = 35.0
    season: int = 2026


@router.post("/laptime")
async def predict_single_laptime(body: LaptimePredictRequest, request: Request):
    loader = request.app.state.model_loader
    laptime_model = loader.get_model("laptime")
    versions = loader.get_current_versions()
    if laptime_model is None:
        raise HTTPException(503, "Laptime model not loaded yet.")

    # Find a race_id for this circuit to look up features
    async with db._pool.acquire() as conn:
        race_row = await conn.fetchrow(
            """SELECT race_id FROM stats.races
               WHERE circuit_id = $1 AND season <= $2
               ORDER BY season DESC, round DESC LIMIT 1""",
            body.circuit_id, body.season,
        )
        if race_row is None:
            raise HTTPException(404, f"No race found for circuit {body.circuit_id}")

        race_id = race_row["race_id"]
        laps = [{
            "lap_number": body.lap_number,
            "compound": body.compound.upper(),
            "tire_age_laps": body.tire_age_laps,
        }]

        features = await build_laptime_features_batch(
            conn, race_id, body.driver_id, laps, body.season
        )

    residual = float(laptime_model.predict(features)[0])
    baseline = get_laptime_baseline(features[0])
    absolute = residual + baseline

    return {
        "predicted_lap_time_ms": int(absolute),
        "baseline_ms": int(baseline),
        "residual_ms": int(residual),
        "model_version": versions.get("laptime", "unknown"),
    }
