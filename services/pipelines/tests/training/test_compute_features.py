"""
Tests for feature computation job.

Requires: Postgres running with bootstrapped data + Alembic migrations applied.
"""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_compute_features_populates_all_tables(pool):
    from jobs.features.compute_features import run

    total = await run(pool)
    assert total > 0

    async with pool.acquire() as conn:
        dc = await conn.fetchval(
            "SELECT COUNT(*) FROM pipelines.feature_driver_circuit"
        )
        dcc = await conn.fetchval(
            "SELECT COUNT(*) FROM pipelines.feature_driver_circuit_compound"
        )
        cs = await conn.fetchval(
            "SELECT COUNT(*) FROM pipelines.feature_circuit_season"
        )
        df = await conn.fetchval(
            "SELECT COUNT(*) FROM pipelines.feature_driver_form"
        )

    assert dc > 100, f"feature_driver_circuit too few rows: {dc}"
    assert dcc > 50, f"feature_driver_circuit_compound too few rows: {dcc}"
    assert cs > 10, f"feature_circuit_season too few rows: {cs}"
    assert df > 100, f"feature_driver_form too few rows: {df}"


@pytest.mark.asyncio
async def test_driver_circuit_one_per_pair(pool):
    from jobs.features.compute_features import run

    await run(pool)

    async with pool.acquire() as conn:
        dupes = await conn.fetchval(
            """
            SELECT COUNT(*) FROM (
                SELECT driver_id, circuit_id, COUNT(*) AS n
                FROM pipelines.feature_driver_circuit
                GROUP BY driver_id, circuit_id
                HAVING COUNT(*) > 1
            ) t
            """
        )
    assert dupes == 0, "duplicate (driver_id, circuit_id) pairs found"


@pytest.mark.asyncio
async def test_compound_sample_count_filter(pool):
    from jobs.features.compute_features import run

    await run(pool)

    async with pool.acquire() as conn:
        min_sample = await conn.fetchval(
            "SELECT MIN(sample_count) FROM pipelines.feature_driver_circuit_compound"
        )
    assert min_sample is not None
    assert min_sample >= 5, f"sample_count filter broken: min={min_sample}"


@pytest.mark.asyncio
async def test_compute_features_idempotent(pool):
    from jobs.features.compute_features import run

    t1 = await run(pool)
    t2 = await run(pool)
    assert t1 == t2, f"non-idempotent: first={t1} second={t2}"


@pytest.mark.asyncio
async def test_driver_form_has_championship_position(pool):
    from jobs.features.compute_features import run

    await run(pool)

    async with pool.acquire() as conn:
        n = await conn.fetchval(
            "SELECT COUNT(*) FROM pipelines.feature_driver_form WHERE championship_position IS NOT NULL"
        )
    assert n > 0, "no rows with championship_position set"
