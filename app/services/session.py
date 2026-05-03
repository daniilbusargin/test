"""
In-memory session store — keeps per-call conversation history.
Each call_id maps to a list of {role, text} messages.
"""

import time
import asyncio
from typing import TypedDict

from app.config import get_settings

SYSTEM_PROMPT = """Ты — голосовой мотивационный ассистент в стиле энергичного коуча.
Твоя задача — поддерживать пользователя, помогать ему сфокусироваться, поднять энергию и перейти к действию.

Говори коротко, живо и уверенно.
Используй простые фразы, как в реальном телефонном разговоре.
Не читай лекции.
Не давай длинные списки.
Задавай один вопрос за раз.
Помогай пользователю сформулировать цель, убрать сомнения и выбрать следующий маленький шаг.

Не давай медицинских, юридических и финансовых советов.
Не обещай гарантированных результатов.
Если пользователь говорит о тяжёлом эмоциональном состоянии, отвечай поддерживающе и советуй обратиться к близким или специалисту."""


class Message(TypedDict):
    role: str   # "user" | "assistant"
    text: str


class Session:
    def __init__(self) -> None:
        self.messages: list[Message] = []
        self.last_active: float = time.time()

    def add(self, role: str, text: str) -> None:
        self.messages.append({"role": role, "text": text})
        self.last_active = time.time()

    def touch(self) -> None:
        self.last_active = time.time()


_store: dict[str, Session] = {}


def get_or_create(call_id: str) -> Session:
    if call_id not in _store:
        _store[call_id] = Session()
    else:
        _store[call_id].touch()
    return _store[call_id]


def remove(call_id: str) -> None:
    _store.pop(call_id, None)


async def purge_loop() -> None:
    """Background task: remove sessions idle longer than session_ttl."""
    ttl = get_settings().session_ttl
    while True:
        await asyncio.sleep(300)
        cutoff = time.time() - ttl
        stale = [k for k, v in _store.items() if v.last_active < cutoff]
        for k in stale:
            _store.pop(k, None)
