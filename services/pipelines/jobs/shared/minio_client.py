from __future__ import annotations

import asyncio
from functools import partial
from io import BytesIO

import boto3
from botocore.exceptions import ClientError
from loguru import logger

from app import config

_client = None


def init_minio() -> None:
    global _client
    _client = boto3.client(
        "s3",
        endpoint_url=config.MINIO_ENDPOINT,
        aws_access_key_id=config.MINIO_ACCESS_KEY,
        aws_secret_access_key=config.MINIO_SECRET_KEY,
    )
    try:
        _client.head_bucket(Bucket=config.MINIO_BUCKET)
    except ClientError:
        _client.create_bucket(Bucket=config.MINIO_BUCKET)
        logger.info(f"created bucket {config.MINIO_BUCKET}")
    logger.info(f"minio client initialized endpoint={config.MINIO_ENDPOINT}")


def close_minio() -> None:
    global _client
    _client = None


async def upload_bytes(key: str, data: bytes) -> None:
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(
        None,
        partial(
            _client.put_object,
            Bucket=config.MINIO_BUCKET,
            Key=key,
            Body=BytesIO(data),
            ContentLength=len(data),
        ),
    )


async def download_bytes(key: str) -> bytes:
    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(
        None,
        partial(_client.get_object, Bucket=config.MINIO_BUCKET, Key=key),
    )
    return response["Body"].read()


async def list_keys(prefix: str = "") -> list[str]:
    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(
        None,
        partial(
            _client.list_objects_v2,
            Bucket=config.MINIO_BUCKET,
            Prefix=prefix,
        ),
    )
    return [obj["Key"] for obj in response.get("Contents", [])]


async def check_health() -> bool:
    if _client is None:
        return False
    try:
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            partial(_client.head_bucket, Bucket=config.MINIO_BUCKET),
        )
        return True
    except (ClientError, Exception):
        return False
