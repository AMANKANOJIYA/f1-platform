from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

POSTGRES_HOST: str = os.environ.get("POSTGRES_HOST", "localhost")
POSTGRES_PORT: int = int(os.environ.get("POSTGRES_PORT", "5432"))
POSTGRES_USER: str = os.environ["POSTGRES_USER"]
POSTGRES_PASSWORD: str = os.environ["POSTGRES_PASSWORD"]
POSTGRES_DB: str = os.environ["POSTGRES_DB"]
POSTGRES_POOL_SIZE: int = int(os.environ.get("POSTGRES_POOL_SIZE", "10"))

REDIS_URL: str = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
STATS_SERVICE_PORT: int = int(os.environ.get("STATS_SERVICE_PORT", "8001"))

TTL_CURRENT: int = 3600    # 1 h — current-season data
TTL_PAST: int = 86400      # 24 h — settled historical data


def get_db_dsn() -> str:
    return (
        f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
        f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
    )
