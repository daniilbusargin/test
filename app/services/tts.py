"""
Yandex SpeechKit TTS — synchronous REST API.
Docs: https://cloud.yandex.ru/docs/speechkit/tts/request
Returns raw OGG/Opus audio bytes.
"""

import httpx
from app.config import get_settings

TTS_URL = "https://tts.api.cloud.yandex.net/speech/v1/tts:synthesize"


async def synthesize(text: str) -> bytes:
    """Convert text to speech; returns OGG Opus audio bytes."""
    settings = get_settings()

    data = {
        "folderId": settings.yandex_folder_id,
        "text": text,
        "lang": "ru-RU",
        "voice": settings.tts_voice,
        "speed": str(settings.tts_speed),
        "format": "oggopus",
    }

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            TTS_URL,
            data=data,
            headers=settings.yandex_auth_header,
        )

    if response.status_code != 200:
        raise RuntimeError(
            f"SpeechKit TTS error {response.status_code}: {response.text}"
        )

    return response.content
