#!/usr/bin/env python3
"""Read-only live Feishu inbox dry-run with bounded pagination.

Fetches at most 250 recent messages and prints aggregate counts only. It never
downloads attachments, writes state, replies, or dispatches workflows.
"""
from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

from classify_message import classify
from feishu_api import FeishuClient


def main() -> int:
    app_id = os.environ.get("FEISHU_APP_ID", "").strip()
    app_secret = os.environ.get("FEISHU_APP_SECRET", "").strip()
    state_path = Path(os.environ["FEISHU_STATE_FILE"])
    if not app_id or not app_secret or not state_path.is_file():
        raise RuntimeError("required configuration unavailable")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    chat_id = str(state.get("chat_id", "")).strip()
    if not chat_id:
        raise RuntimeError("chat configuration unavailable")

    client = FeishuClient(app_id, app_secret)
    client.authenticate()
    messages = client.list_messages(chat_id, page_size=50, max_pages=5, sort_type="ByCreateTimeDesc")
    results = [classify(m) for m in messages]
    types = Counter(str(m.get("msg_type", "unknown")) for m in messages)
    routes = Counter(x["task_type"] for x in results)
    reasons = Counter(x["classification_reason"] for x in results)
    print("dry_run=success")
    print(f"messages_read={len(messages)}")
    print("message_types=" + json.dumps(types, sort_keys=True))
    print("classification_counts=" + json.dumps(routes, sort_keys=True))
    print("classification_reasons=" + json.dumps(reasons, sort_keys=True))
    print("pagination_limit=250")
    print("side_effects=none")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"dry_run=failed error={type(exc).__name__}")
        raise SystemExit(1)
