from __future__ import annotations

"""
Temporary audio file store — saves TTS output so Exolve can fetch it via URL.

Two modes:
  1. Local (default) — files are served by FastAPI's /audio/{filename} endpoint.
  2. S3 (Yandex Object Storage) — files are uploaded and a public URL is returned.
     Enable by setting S3_BUCKET in .env.
"""

import os
import uuid
import asyncio
from pathlib import Path

import httpx

from app.config import get_settings

_AUDIO_DIR = Path("audio_tmp")


def _local_path(filename: str) -> Path:
    _AUDIO_DIR.mkdir(exist_ok=True)
    return _AUDIO_DIR / filename


async def save_and_get_url(audio_bytes: bytes, ext: str = "ogg") -> str:
    settings = get_settings()
    filename = f"{uuid.uuid4().hex}.{ext}"

    if settings.s3_bucket:
        return await _upload_to_s3(audio_bytes, filename, settings)

    # Local fallback
    path = _local_path(filename)
    path.write_bytes(audio_bytes)
    return f"{settings.public_base_url}/audio/{filename}"


async def _upload_to_s3(audio_bytes: bytes, filename: str, settings) -> str:
    """Upload to Yandex Object Storage via S3-compatible API."""
    import boto3
    from botocore.config import Config

    loop = asyncio.get_event_loop()

    def _upload():
        s3 = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
            config=Config(signature_version="s3v4"),
        )
        s3.put_object(
            Bucket=settings.s3_bucket,
            Key=f"tts/{filename}",
            Body=audio_bytes,
            ContentType="audio/ogg",
            ACL="public-read",
        )

    await loop.run_in_executor(None, _upload)
    return f"{settings.s3_endpoint}/{settings.s3_bucket}/tts/{filename}"


def get_local_file(filename: str) -> Path | None:
    path = _local_path(filename)
    return path if path.exists() else None
