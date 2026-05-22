from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query

import asyncpg

from .. import db
from ..models.registry import ModelHistory, ModelHistoryEntry, ModelInfo

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=list[ModelInfo])
async def list_active_models(conn: asyncpg.Connection = Depends(db.get_db)):
    rows = await conn.fetch(
        """
        SELECT model_name, version, artifact_path, is_active,
               trained_at_ms, metrics_json, feature_schema,
               hyperparameters, notes
        FROM predict.model_metadata
        WHERE is_active = TRUE
        ORDER BY model_name
        """
    )
    return [
        ModelInfo(
            model_name=r["model_name"],
            version=r["version"],
            artifact_path=r["artifact_path"],
            is_active=r["is_active"],
            trained_at_ms=r["trained_at_ms"],
            metrics_json=json.loads(r["metrics_json"]) if isinstance(r["metrics_json"], str) else r["metrics_json"],
            feature_schema=json.loads(r["feature_schema"]) if isinstance(r["feature_schema"], str) else r["feature_schema"],
            hyperparameters=json.loads(r["hyperparameters"]) if isinstance(r["hyperparameters"], str) else r["hyperparameters"],
            notes=r["notes"],
        )
        for r in rows
    ]


@router.get("/{model_name}/history", response_model=ModelHistory)
async def model_history(
    model_name: str,
    limit: int = Query(default=20, ge=1, le=100),
    conn: asyncpg.Connection = Depends(db.get_db),
):
    rows = await conn.fetch(
        """
        SELECT version, artifact_path, is_active, trained_at_ms,
               metrics_json, notes
        FROM predict.model_metadata
        WHERE model_name = $1
        ORDER BY trained_at_ms DESC
        LIMIT $2
        """,
        model_name,
        limit,
    )
    return ModelHistory(
        model_name=model_name,
        versions=[
            ModelHistoryEntry(
                version=r["version"],
                artifact_path=r["artifact_path"],
                is_active=r["is_active"],
                trained_at_ms=r["trained_at_ms"],
                metrics_json=json.loads(r["metrics_json"]) if isinstance(r["metrics_json"], str) else r["metrics_json"],
                notes=r["notes"],
            )
            for r in rows
        ],
    )
