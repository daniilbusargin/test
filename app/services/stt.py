"""
Yandex SpeechKit STT — synchronous REST API.
Docs: https://cloud.yandex.ru/docs/speechkit/stt/api/request-api
"""

import httpx
from app.config import get_settings

STT_URL = "https://stt.api.cloud.yandex.net/speech/v1/stt:recognize"


async def recognize(audio_bytes: bytes, mime_type: str = "audio/ogg") -> str:
    """
    Send raw audio bytes to Yandex SpeechKit and return recognised text.
    Supported formats: audio/ogg (opus), audio/pcm, audio/mp3, audio/wav, audio/flac.
    """
    settings = get_settings()

    params = {
        "folderId": settings.yandex_folder_id,
        "lang": settings.stt_language,
        "format": _format_from_mime(mime_type),
    }

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            STT_URL,
            content=audio_bytes,
            params=params,
            headers={
                **settings.yandex_auth_header,
                "Content-Type": mime_type,
            },
        )

    if response.status_code != 200:
        raise RuntimeError(
            f"SpeechKit STT error {response.status_code}: {response.text}"
        )

    data = response.json()
    return data.get("result", "")


def _format_from_mime(mime: str) -> str:
    mapping = {
        "audio/ogg": "oggopus",
        "audio/opus": "oggopus",
        "audio/pcm": "lpcm",
        "audio/wav": "lpcm",
        "audio/mp3": "mp3",
        "audio/mpeg": "mp3",
        "audio/flac": "flac",
    }
    return mapping.get(mime.split(";")[0].strip(), "oggopus")
