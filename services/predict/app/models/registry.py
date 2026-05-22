from __future__ import annotations

from pydantic import BaseModel


class ModelInfo(BaseModel):
    model_name: str
    version: str
    artifact_path: str
    is_active: bool
    trained_at_ms: int
    metrics_json: dict
    feature_schema: list
    hyperparameters: dict
    notes: str | None = None


class ModelHistoryEntry(BaseModel):
    version: str
    artifact_path: str
    is_active: bool
    trained_at_ms: int
    metrics_json: dict
    notes: str | None = None


class ModelHistory(BaseModel):
    model_name: str
    versions: list[ModelHistoryEntry]
