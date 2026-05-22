from __future__ import annotations

import asyncio
from io import BytesIO
from typing import Any

import asyncpg
import joblib
from loguru import logger

from . import minio_client


class ModelLoader:
    def __init__(self, pool: asyncpg.Pool, poll_interval: int = 300):
        self._pool = pool
        self._poll_interval = poll_interval
        self._models: dict[str, Any] = {}
        self._versions: dict[str, str] = {}
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._poll_loop())
        logger.info(f"model loader started poll_interval={self._poll_interval}s")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("model loader stopped")

    def get_model(self, model_name: str) -> Any | None:
        return self._models.get(model_name)

    def get_current_versions(self) -> dict[str, str]:
        return dict(self._versions)

    async def _poll_loop(self) -> None:
        while True:
            try:
                await self._poll_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("model loader poll error")
            await asyncio.sleep(self._poll_interval)

    async def _poll_once(self) -> None:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT model_name, version, artifact_path
                FROM predict.model_metadata
                WHERE is_active = TRUE
                """
            )

        if not rows:
            logger.debug("model loader: 0 active models in registry")
            return

        for row in rows:
            name = row["model_name"]
            version = row["version"]
            artifact_path = row["artifact_path"]

            if self._versions.get(name) == version:
                continue

            try:
                data = await minio_client.download_bytes(artifact_path)
                model = joblib.load(BytesIO(data))
                self._models[name] = model
                self._versions[name] = version
                logger.info(f"swapped {name} to {version}")
            except Exception:
                logger.exception(f"failed to load {name} v{version}")
