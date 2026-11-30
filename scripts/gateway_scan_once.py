#!/usr/bin/env python3
"""One-shot Gateway inbox scan.

Persists only sanitized classifications in private incoming/gateway_state.json.
No attachment downloads, Feishu replies, or downstream workflow dispatch.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from classify_message import classify
from feishu_api import FeishuClient
from gateway_state import (
    advance_watermark,
    empty_state,
    feishu_start_time_seconds,
    record_message,
)
from github_contents import GitHubContents

PRIVATE_REPO = "dryink965/textbook-translation-automation"
STATE_BRANCH = "book-inbox"
GATEWAY_STATE_PATH = "incoming/gateway_state.json"
MAX_PAGES = 10


def message_content(message: dict) -> dict:
    raw = (message.get("body") or {}).get("content", "{}")
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def main() -> int:
    app_id = os.environ.get("FEISHU_APP_ID", "").strip()
    app_secret = os.environ.get("FEISHU_APP_SECRET", "").strip()
    pat = os.environ.get("RUNNER_PAT", "").strip()
    legacy_state_file = Path(os.environ["FEISHU_STATE_FILE"])
    if not app_id or not app_secret or not pat or not legacy_state_file.is_file():
        raise RuntimeError("required configuration unavailable")
    chat_id = str(json.loads(legacy_state_file.read_text(encoding="utf-8")).get("chat_id", "")).strip()
    if not chat_id:
        raise RuntimeError("Feishu chat configuration unavailable")

    storage = GitHubContents(pat, PRIVATE_REPO, STATE_BRANCH)
    state, state_sha = storage.read_json(GATEWAY_STATE_PATH)
    if state is None:
        chat_hash = hashlib.sha256(chat_id.encode("utf-8")).hexdigest()
        state = empty_state(chat_hash)
    start_time = feishu_start_time_seconds(state, overlap_seconds=60)

    client = FeishuClient(app_id, app_secret)
    client.authenticate()
    messages = client.list_messages(
        chat_id, start_time_ms=str(int(start_time) * 1000) if start_time else None,
        page_size=50, max_pages=MAX_PAGES, sort_type="ByCreateTimeAsc",
    )

    new_count = 0
    route_counts: dict[str, int] = {}
    for message in sorted(messages, key=lambda m: int(m.get("create_time", "0"))):
        sender = message.get("sender") or {}
        if sender.get("sender_type") != "user":
            continue
        envelope = classify(message)
        route = envelope["task_type"]
        route_counts[route] = route_counts.get(route, 0) + 1
        content = message_content(message)
        if record_message(
            state,
            chat_id,
            str(message["message_id"]),
            str(message.get("create_time", "0")),
            envelope,
            source={
                "message_id": str(message.get("message_id", "")),
                "msg_type": str(message.get("msg_type", "")),
                "file_key": str(content.get("file_key", "")),
                "file_name": str(content.get("file_name", "")),
            },
        ):
            new_count += 1
