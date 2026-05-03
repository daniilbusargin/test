"""
YandexGPT chat completion via Foundation Models REST API.
Docs: https://cloud.yandex.ru/docs/foundation-models/text-generation/api-ref/TextGeneration/completion
"""

import httpx
from app.config import get_settings
from app.services.session import Message, SYSTEM_PROMPT

COMPLETION_URL = (
    "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
)


async def chat(history: list[Message]) -> str:
    """
    Send the full conversation history to YandexGPT and return the reply text.
    `history` contains only user/assistant turns; system prompt is prepended here.
    """
    settings = get_settings()

    messages = [{"role": "system", "text": SYSTEM_PROMPT}]
    for msg in history:
        messages.append({"role": msg["role"], "text": msg["text"]})

    payload = {
        "modelUri": settings.gpt_model_uri,
        "completionOptions": {
            "stream": False,
            "temperature": 0.7,
            "maxTokens": 200,
        },
        "messages": messages,
    }

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            COMPLETION_URL,
            json=payload,
            headers={
                **settings.yandex_auth_header,
                "x-folder-id": settings.yandex_folder_id,
            },
        )

    if response.status_code != 200:
        raise RuntimeError(
            f"YandexGPT error {response.status_code}: {response.text}"
        )

    result = response.json()
    alternatives = result.get("result", {}).get("alternatives", [])
    if not alternatives:
        raise RuntimeError("YandexGPT returned no alternatives")

    return alternatives[0]["message"]["text"].strip()
