from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Yandex Cloud
    yandex_api_key: str = ""
    yandex_folder_id: str = ""
    yandex_iam_token: str = ""          # alternative to api key

    # YandexGPT model uri — override if needed
    yandexgpt_model_uri: str = ""       # e.g. gpt://<folder_id>/yandexgpt/latest

    # Yandex Object Storage (optional — used to host TTS audio files)
    s3_bucket: str = ""
    s3_endpoint: str = "https://storage.yandexcloud.net"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""

    # MTS Exolve
    exolve_api_key: str = ""            # for outbound calls if needed
    exolve_webhook_secret: str = ""     # HMAC secret for request verification

    # Backend public URL (used to build audio file URLs returned to Exolve)
    public_base_url: str = "http://localhost:8000"

    # Dialogue log directory
    log_dir: str = "logs"

    # TTS speaker voice (Yandex SpeechKit voices: alena, filipp, ermil, jane, …)
    tts_voice: str = "alena"
    tts_speed: float = 1.1             # slightly faster for coach energy

    # STT language
    stt_language: str = "ru-RU"

    # Session TTL in seconds (inactive sessions are purged)
    session_ttl: int = 3600

    @property
    def yandex_auth_header(self) -> dict[str, str]:
        if self.yandex_api_key:
            return {"Authorization": f"Api-Key {self.yandex_api_key}"}
        return {"Authorization": f"Bearer {self.yandex_iam_token}"}

    @property
    def gpt_model_uri(self) -> str:
        if self.yandexgpt_model_uri:
            return self.yandexgpt_model_uri
        return f"gpt://{self.yandex_folder_id}/yandexgpt/latest"


@lru_cache
def get_settings() -> Settings:
    return Settings()
