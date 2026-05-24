"""
Model promotion — gating logic, MinIO upload, and atomic DB swap.

Both promoted and non-promoted models are saved (history retention).
Promotion atomically deactivates the previous active version.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from io import BytesIO

import asyncpg
from loguru import logger

from jobs.shared import minio_client


@dataclass
class PromotionDecision:
    promote: bool
    reason: str


async def should_promote(
    model_name: str,
    new_metrics: dict,
    pool: asyncpg.Pool,
) -> PromotionDecision:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT version, metrics_json
            FROM predict.model_metadata
            WHERE model_name = $1 AND is_active = TRUE
            """,
            model_name,
        )

    if row is None:
        return PromotionDecision(True, "bootstrap: first model")

    current_metrics = json.loads(row["metrics_json"]) if row["metrics_json"] else {}
    current_mape = current_metrics.get("mape")
    new_mape = new_metrics.get("mape")

    if current_mape is None:
        return PromotionDecision(True, "current model has no MAPE metric")

    if new_mape is None:
        return PromotionDecision(False, "new model has no MAPE metric")

    if new_mape >= current_mape - 0.0005:
        return PromotionDecision(
            False,
            f"MAPE not improved: {new_mape:.5f} vs {current_mape:.5f} (need >{current_mape - 0.0005:.5f})",
        )

    if not new_metrics.get("sanity_checks_passed", False):
        return PromotionDecision(
            False,
            f"sanity check failed: {new_metrics.get('sanity_reason', 'unknown')}",
        )

    for segment in ["dry_mape", "wet_mape"]:
        cur_val = current_metrics.get(segment)
        new_val = new_metrics.get(segment)
        if cur_val is not None and new_val is not None:
            if new_val >= cur_val + 0.005:
                return PromotionDecision(
                    False,
                    f"regression in {segment}: {new_val:.5f} vs {cur_val:.5f}",
                )

    return PromotionDecision(True, "all gates passed")


async def save_and_maybe_promote(
    pool: asyncpg.Pool,
    model_name: str,
    version: str,
    model_bytes: bytes,
    metrics: dict,
    feature_schema: list[str],
    hyperparameters: dict,
    promote: bool,
    notes: str = "",
) -> str:
    artifact_path = f"models/{model_name}/{version}/model.joblib"
    metadata_path = f"models/{model_name}/{version}/metadata.json"

    await minio_client.upload_bytes(artifact_path, model_bytes)
    await minio_client.upload_bytes(
        metadata_path,
        json.dumps(metrics, indent=2).encode(),
    )
    logger.info(f"uploaded artifacts to MinIO: {artifact_path}")

    trained_at_ms = int(time.time() * 1000)
    metrics_json = json.dumps(metrics)
    feature_json = json.dumps(feature_schema)
    hyper_json = json.dumps(hyperparameters)

    async with pool.acquire() as conn:
        async with conn.transaction():
            if promote:
                await conn.execute(
                    """
                    UPDATE predict.model_metadata
                    SET is_active = FALSE
                    WHERE model_name = $1 AND is_active = TRUE
                    """,
                    model_name,
                )

            await conn.execute(
                """
                INSERT INTO predict.model_metadata
                    (model_name, version, artifact_path, is_active, trained_at_ms,
                     metrics_json, feature_schema, hyperparameters, notes)
                VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7::jsonb, $8::jsonb, $9)
                ON CONFLICT (model_name, version) DO UPDATE SET
                    artifact_path   = EXCLUDED.artifact_path,
                    is_active       = EXCLUDED.is_active,
                    trained_at_ms   = EXCLUDED.trained_at_ms,
                    metrics_json    = EXCLUDED.metrics_json,
                    feature_schema  = EXCLUDED.feature_schema,
                    hyperparameters = EXCLUDED.hyperparameters,
                    notes           = EXCLUDED.notes
                """,
                model_name,
                version,
                artifact_path,
                promote,
                trained_at_ms,
                metrics_json,
                feature_json,
                hyper_json,
                notes,
            )

    action = "promoted" if promote else "saved (not promoted)"
    logger.info(f"{model_name} {version} {action}")
    return artifact_path
