#!/usr/bin/env python3
"""Private Gateway inbox state helpers.

The state is intended to live in the private textbook data repository at
incoming/gateway_state.json, separate from the legacy feishu_state.json.
This module is local-only: callers decide when to persist it.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
MAX_PROCESSED = 5000


def message_key(chat_id: str, message_id: str) -> str:
    raw = f"feishu:{chat_id}:{message_id}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def empty_state(chat_id_hash: str) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "chat_id_hash": chat_id_hash,
        "last_create_time": "0",
        "processed": {},
        "updated_at": None,
    }


def load_state(path: Path, chat_id: str) -> dict[str, Any]:
    chat_hash = hashlib.sha256(chat_id.encode("utf-8")).hexdigest()
    if not path.exists():
        return empty_state(chat_hash)
    state = json.loads(path.read_text(encoding="utf-8"))
    if state.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported gateway state schema")
    if state.get("chat_id_hash") != chat_hash:
        raise ValueError("gateway state belongs to a different chat")
    if not isinstance(state.get("processed"), dict):
        raise ValueError("invalid processed-message index")
    state.setdefault("last_create_time", "0")
    return state


def record_message(
    state: dict[str, Any],
    chat_id: str,
    message_id: str,
    create_time: str,
    task: dict[str, Any],
    source: dict[str, Any] | None = None,
) -> bool:
    """Record once; return False for a previously recorded message."""
    key = message_key(chat_id, message_id)
    processed = state.setdefault("processed", {})
    if key in processed:
        return False
    processed[key] = {
        "create_time": str(create_time),
        "task_id": task["task_id"],
        "task_type": task["task_type"],
        "status": task["status"],
        "source": {k: v for k, v in (source or {}).items() if k in {"message_id", "msg_type", "file_key", "file_name", "text"} and v},
    }
    if len(processed) > MAX_PROCESSED:
        ordered = sorted(
            processed.items(),
            key=lambda item: int(item[1].get("create_time", "0")),
        )
        for old_key, _ in ordered[: len(processed) - MAX_PROCESSED]:
            processed.pop(old_key, None)
    return True


def advance_watermark(state: dict[str, Any], messages: list[dict[str, Any]]) -> None:
    """Advance only to the greatest create_time in the fully handled batch."""
    newest = max((int(m.get("create_time", "0")) for m in messages), default=0)
    current = int(state.get("last_create_time", "0"))
    if newest > current:
        state["last_create_time"] = str(newest)


def feishu_start_time_seconds(state: dict[str, Any], overlap_seconds: int = 60) -> str | None:
    """Return a conservative Feishu start_time with overlap for late arrivals."""
    watermark = int(state.get("last_create_time", "0"))
    if watermark <= 0:
        return None
    return str(max(0, watermark // 1000 - max(0, overlap_seconds)))


def save_state_atomic(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(state, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass
