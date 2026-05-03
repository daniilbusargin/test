"""
Append each dialogue turn to a per-call JSONL log file.
File: <log_dir>/<call_id>.jsonl
"""

import json
import os
from datetime import datetime, timezone

from app.config import get_settings


def log_turn(call_id: str, role: str, text: str) -> None:
    settings = get_settings()
    os.makedirs(settings.log_dir, exist_ok=True)

    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "call_id": call_id,
        "role": role,
        "text": text,
    }

    log_path = os.path.join(settings.log_dir, f"{call_id}.jsonl")
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
