from __future__ import annotations

"""
MTS Exolve Voice API webhook router.

Call flow:
  1. POST /webhook/call       — Exolve notifies us of an incoming call.
                                We reply with: play greeting TTS, then record.
  2. POST /webhook/recording  — Exolve sends the recorded user audio (base64 or
                                multipart). We STT→LLM→TTS and reply with the
                                next play+record cycle.
  3. POST /webhook/hangup     — Call ended; we clean up the session.

Exolve action schema used in responses:
  https://developers.exolve.ru/docs/voice-api (JSON commands format)

  { "commands": [
      { "type": "play",   "url": "<audio_url>" },
      { "type": "record", "maxDuration": 15, "silenceTimeout": 1.5,
        "callbackUrl": "<public_base_url>/webhook/recording" }
  ]}

  or for hangup:
  { "commands": [ { "type": "hangup" } ] }
"""

import base64
import hashlib
import hmac
import logging

from fastapi import APIRouter, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.services import session as session_svc
from app.services.dialogue_logger import log_turn
from app.services import stt, tts, llm
from app.services.audio_store import save_and_get_url

router = APIRouter(prefix="/webhook", tags=["exolve"])
logger = logging.getLogger(__name__)

GREETING = (
    "Привет! Я твой личный коуч-мотиватор. "
    "Говори — я слушаю. Что сейчас на повестке?"
)

FALLBACK = (
    "Хм, кажется, я не расслышал. Попробуй ещё раз — "
    "говори чуть громче и чётче!"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _verify_signature(body: bytes, signature: str | None) -> None:
    """Optional HMAC-SHA256 verification of Exolve webhook requests."""
    secret = get_settings().exolve_webhook_secret
    if not secret:
        return
    if not signature:
        raise HTTPException(status_code=401, detail="Missing X-Exolve-Signature")
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=401, detail="Invalid signature")


def _commands(*cmds: dict) -> JSONResponse:
    return JSONResponse({"commands": list(cmds)})


def _play_cmd(url: str) -> dict:
    return {"type": "play", "url": url}


def _record_cmd() -> dict:
    settings = get_settings()
    return {
        "type": "record",
        "maxDuration": 15,
        "silenceTimeout": 1.5,
        "callbackUrl": f"{settings.public_base_url}/webhook/recording",
    }


def _hangup_cmd() -> dict:
    return {"type": "hangup"}


async def _tts_url(text: str) -> str:
    audio_bytes = await tts.synthesize(text)
    return await save_and_get_url(audio_bytes)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/call")
async def incoming_call(
    request: Request,
    x_exolve_signature: str | None = Header(default=None),
) -> Response:
    """
    Triggered when a call arrives on the Exolve number.
    Expected body (JSON):
      { "callId": "...", "direction": "incoming", "callerNumber": "..." }
    """
    body = await request.body()
    _verify_signature(body, x_exolve_signature)

    data = await request.json()
    call_id: str = data.get("callId", "unknown")
    caller: str = data.get("callerNumber", "unknown")

    logger.info("Incoming call: call_id=%s caller=%s", call_id, caller)

    session = session_svc.get_or_create(call_id)
    session.touch()

    try:
        greeting_url = await _tts_url(GREETING)
    except Exception as exc:
        logger.error("TTS greeting failed: %s", exc)
        # Gracefully degrade — use Exolve built-in speak if TTS is unavailable
        return _commands(
            {"type": "speak", "text": GREETING, "lang": "ru-RU"},
            _record_cmd(),
        )

    log_turn(call_id, "assistant", GREETING)
    session.add("assistant", GREETING)

    return _commands(_play_cmd(greeting_url), _record_cmd())


@router.post("/recording")
async def recording_received(
    request: Request,
    x_exolve_signature: str | None = Header(default=None),
) -> Response:
    """
    Triggered after Exolve finishes recording a user utterance.

    Expected body (JSON):
      {
        "callId": "...",
        "recording": {
          "url":      "<direct download URL>",   // preferred
          "data":     "<base64-encoded audio>",  // fallback
          "mimeType": "audio/ogg"
        }
      }
    """
    body = await request.body()
    _verify_signature(body, x_exolve_signature)

    data = await request.json()
    call_id: str = data.get("callId", "unknown")
    recording: dict = data.get("recording", {})

    logger.info("Recording received: call_id=%s", call_id)

    session = session_svc.get_or_create(call_id)

    # -- 1. Obtain raw audio bytes ----------------------------------------
    audio_bytes: bytes | None = None
    mime_type = recording.get("mimeType", "audio/ogg")

    if audio_url := recording.get("url"):
        try:
            import httpx as _httpx
            async with _httpx.AsyncClient(timeout=20) as client:
                resp = await client.get(audio_url)
                resp.raise_for_status()
                audio_bytes = resp.content
        except Exception as exc:
            logger.warning("Failed to fetch recording URL: %s", exc)

    if audio_bytes is None and (b64 := recording.get("data")):
        audio_bytes = base64.b64decode(b64)

    if not audio_bytes:
        logger.warning("No audio data in recording callback for call %s", call_id)
        fallback_url = await _tts_url(FALLBACK)
        return _commands(_play_cmd(fallback_url), _record_cmd())

    # -- 2. STT --------------------------------------------------------------
    try:
        user_text = await stt.recognize(audio_bytes, mime_type)
    except Exception as exc:
        logger.error("STT failed for call %s: %s", call_id, exc)
        fallback_url = await _tts_url(FALLBACK)
        return _commands(_play_cmd(fallback_url), _record_cmd())

    if not user_text.strip():
        logger.info("Empty STT result for call %s", call_id)
        fallback_url = await _tts_url(FALLBACK)
        return _commands(_play_cmd(fallback_url), _record_cmd())

    logger.info("STT result [%s]: %s", call_id, user_text)
    log_turn(call_id, "user", user_text)
    session.add("user", user_text)

    # -- 3. LLM --------------------------------------------------------------
    try:
        reply_text = await llm.chat(session.messages)
    except Exception as exc:
        logger.error("LLM failed for call %s: %s", call_id, exc)
        fallback_url = await _tts_url(
            "Секунду, что-то пошло не так. Попробуй ещё раз!"
        )
        return _commands(_play_cmd(fallback_url), _record_cmd())

    logger.info("LLM reply [%s]: %s", call_id, reply_text)
    log_turn(call_id, "assistant", reply_text)
    session.add("assistant", reply_text)

    # -- 4. TTS --------------------------------------------------------------
    try:
        reply_url = await _tts_url(reply_text)
    except Exception as exc:
        logger.error("TTS reply failed for call %s: %s", call_id, exc)
        return _commands(
            {"type": "speak", "text": reply_text, "lang": "ru-RU"},
            _record_cmd(),
        )

    return _commands(_play_cmd(reply_url), _record_cmd())


@router.post("/hangup")
async def call_ended(
    request: Request,
    x_exolve_signature: str | None = Header(default=None),
) -> Response:
    """Triggered when the caller hangs up."""
    body = await request.body()
    _verify_signature(body, x_exolve_signature)

    data = await request.json()
    call_id: str = data.get("callId", "unknown")

    logger.info("Call ended: call_id=%s", call_id)
    session_svc.remove(call_id)

    return JSONResponse({"status": "ok"})
