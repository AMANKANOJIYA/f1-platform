"""
Tests for Layer 1 lap-time training job.

Requires: Postgres with data + MinIO running.
These are integration tests — they actually train a model on real data.
"""

from __future__ import annotations

import json

import pytest


async def _ensure_features(pool):
    """Run feature computation if tables are empty."""
    async with pool.acquire() as conn:
        n = await conn.fetchval(
            "SELECT COUNT(*) FROM pipelines.feature_driver_circuit"
        )
    if n == 0:
        from jobs.features.compute_features import run
        await run(pool)


@pytest.mark.asyncio
async def test_train_laptime_completes(pool):
    await _ensure_features(pool)

    from jobs.training.train_laptime import run

    result = await run(pool)

    assert result["version"].startswith("v")
    assert "metrics" in result
    assert result["metrics"]["mae_ms"] > 0
    assert result["metrics"]["mape"] > 0


@pytest.mark.asyncio
async def test_train_laptime_writes_training_run(pool):
    await _ensure_features(pool)

    from jobs.training.train_laptime import run

    await run(pool)

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT status, metrics_json, output_version, promoted
            FROM pipelines.training_runs
            WHERE job_name = 'train_laptime'
            ORDER BY started_at_ms DESC LIMIT 1
            """
        )

    assert row is not None
    assert row["status"] == "success"
    assert row["output_version"] is not None
    metrics = json.loads(row["metrics_json"])
    assert "mae_ms" in metrics
    assert "mape" in metrics


@pytest.mark.asyncio
async def test_train_laptime_bootstrap_promotion(pool):
    """First model should always be promoted (bootstrap gate)."""
    await _ensure_features(pool)

    async with pool.acquire() as conn:
        await conn.execute(
            "DELETE FROM predict.model_metadata WHERE model_name = 'laptime'"
        )

    from jobs.training.train_laptime import run

    result = await run(pool)
    assert result["promoted"] is True
    assert result["reason"] == "bootstrap: first model"

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT version, is_active, metrics_json
            FROM predict.model_metadata
            WHERE model_name = 'laptime' AND is_active = TRUE
            """
        )
    assert row is not None
    assert row["is_active"] is True


@pytest.mark.asyncio
async def test_train_laptime_no_regression_promotion(pool):
    """Second immediate training should NOT be promoted (MAPE not improved)."""
    await _ensure_features(pool)

    async with pool.acquire() as conn:
        await conn.execute(
            "DELETE FROM predict.model_metadata WHERE model_name = 'laptime'"
        )

    from jobs.training.train_laptime import run

    r1 = await run(pool)
    r2 = await run(pool)

    assert r1["promoted"] is True
    assert r2["promoted"] is False, f"second run promoted unexpectedly: {r2['reason']}"

    async with pool.acquire() as conn:
        count = await conn.fetchval(
            "SELECT COUNT(*) FROM predict.model_metadata WHERE model_name = 'laptime'"
        )
    assert count >= 2, "both models should be saved (history retention)"
