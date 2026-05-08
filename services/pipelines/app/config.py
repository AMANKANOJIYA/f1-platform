from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

POSTGRES_HOST: str = os.environ.get("POSTGRES_HOST", "localhost")
POSTGRES_PORT: int = int(os.environ.get("POSTGRES_PORT", "5432"))
POSTGRES_USER: str = os.environ["POSTGRES_USER"]
POSTGRES_PASSWORD: str = os.environ["POSTGRES_PASSWORD"]
POSTGRES_DB: str = os.environ["POSTGRES_DB"]
POSTGRES_POOL_SIZE: int = int(os.environ.get("POSTGRES_POOL_SIZE", "5"))

PIPELINES_SERVICE_PORT: int = int(os.environ.get("PIPELINES_SERVICE_PORT", "8002"))
PIPELINES_TIMEZONE: str = os.environ.get("PIPELINES_TIMEZONE", "UTC")
FASTF1_CACHE_DIR: str = os.environ.get("FASTF1_CACHE_DIR", "/var/cache/fastf1")


def get_db_dsn() -> str:
    return (
        f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
        f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
    )
