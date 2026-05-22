from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

def _build_dsn() -> str:
    explicit = os.environ.get("POSTGRES_DSN")
    if explicit:
        return explicit
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5432")
    user = os.environ.get("POSTGRES_USER", "f1")
    password = os.environ.get("POSTGRES_PASSWORD", "f1")
    db = os.environ.get("POSTGRES_DB", "f1")
    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


POSTGRES_DSN: str = _build_dsn()
REDIS_URL: str = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

MINIO_ENDPOINT: str = os.environ.get("MINIO_ENDPOINT", "http://localhost:9000")
MINIO_ACCESS_KEY: str = os.environ.get("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY: str = os.environ.get("MINIO_SECRET_KEY", "minioadmin")
MINIO_BUCKET: str = os.environ.get("MINIO_BUCKET", "f1-platform-models")

MODEL_POLL_INTERVAL_SECONDS: int = int(
    os.environ.get("MODEL_POLL_INTERVAL_SECONDS", "300")
)
LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "INFO")
PREDICT_SERVICE_PORT: int = int(os.environ.get("PREDICT_SERVICE_PORT", "8003"))
