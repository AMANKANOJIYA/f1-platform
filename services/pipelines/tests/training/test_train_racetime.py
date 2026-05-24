"""
Tests for Layer 2 race-time training job.

Requires: Postgres with data + MinIO running.
"""

from __future__ import annotations

import json

import pytest


async def _ensure_features(pool):
    async with pool.acquire() as conn:
        n = await conn.fetchval(
            "SELECT COUNT(*) FROM pipelines.feature_driver_circuit"
        )
    if n == 0:
        from jobs.features.compute_features import run
        await run(pool)


@pytest.mark.asyncio
async def test_train_racetime_completes(pool):
    await _ensure_features(pool)

    from jobs.training.train_racetime import run

    result = await run(pool)

    assert result["version"].startswith("v")
    assert "metrics" in result
    assert result["metrics"]["mae_ms"] > 0


@pytest.mark.asyncio
async def test_train_racetime_writes_training_run(pool):
    await _ensure_features(pool)

    from jobs.training.train_racetime import run

    await run(pool)

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT status, metrics_json, output_version, promoted
            FROM pipelines.training_runs
            WHERE job_name = 'train_racetime'
            ORDER BY started_at_ms DESC LIMIT 1
            """
        )

    assert row is not None
    assert row["status"] == "success"
    assert row["output_version"] is not None


@pytest.mark.asyncio
async def test_train_racetime_bootstrap_promotion(pool):
    await _ensure_features(pool)

    async with pool.acquire() as conn:
        await conn.execute(
            "DELETE FROM predict.model_metadata WHERE model_name = 'racetime'"
        )

    from jobs.training.train_racetime import run

    result = await run(pool)
    assert result["promoted"] is True

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT version, is_active
            FROM predict.model_metadata
            WHERE model_name = 'racetime' AND is_active = TRUE
            """
        )
    assert row is not None
    assert row["is_active"] is True


@pytest.mark.asyncio
async def test_train_racetime_minio_artifacts(pool):
    await _ensure_features(pool)

    async with pool.acquire() as conn:
        await conn.execute(
            "DELETE FROM predict.model_metadata WHERE model_name = 'racetime'"
        )

    from jobs.training.train_racetime import run

    result = await run(pool)
    version = result["version"]

    from jobs.shared import minio_client

    keys = await minio_client.list_keys(f"models/racetime/{version}/")
    assert any("model.joblib" in k for k in keys), f"model artifact missing: {keys}"
    assert any("metadata.json" in k for k in keys), f"metadata artifact missing: {keys}"
