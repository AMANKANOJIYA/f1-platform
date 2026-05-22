from __future__ import annotations

import json
from typing import Any, Awaitable, Callable, TypeVar

import redis.asyncio as aioredis

from . import config

_redis: aioredis.Redis | None = None

T = TypeVar("T")


async def init_redis() -> None:
    global _redis
    _redis = await aioredis.from_url(config.REDIS_URL, decode_responses=True)


async def close_redis() -> None:
    global _redis
    if _redis:
        await _redis.aclose()
        _redis = None


async def cached_or_compute(
    key: str,
    ttl: int,
    compute_fn: Callable[[], Awaitable[T]],
) -> T:
    raw = await _redis.get(key)
    if raw is not None:
        return json.loads(raw)

    result = await compute_fn()

    if result is not None:
        await _redis.set(key, json.dumps(result, default=str), ex=ttl)

    return result
