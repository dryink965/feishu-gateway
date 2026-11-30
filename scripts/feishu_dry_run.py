#!/usr/bin/env python3
"""Read-only live Feishu inbox dry-run.

Fetches a bounded page of recent messages, classifies them, and prints only
aggregate counts. It never downloads attachments, writes state, replies, or
dispatches workflows.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

from classify_message import classify


def api_json(url: str, token: str | None = None, body: dict | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.loads(res.read().decode("utf-8"))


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

    auth = api_json(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        body={"app_id": app_id, "app_secret": app_secret},
    )
    if auth.get("code") != 0 or not auth.get("tenant_access_token"):
        raise RuntimeError("Feishu authentication rejected")
    token = auth["tenant_access_token"]
    query = urllib.parse.urlencode({
        "container_id_type": "chat",
        "container_id": chat_id,
        "sort_type": "ByCreateTimeDesc",
        "page_size": "50",
    })
    payload = api_json(f"https://open.feishu.cn/open-apis/im/v1/messages?{query}", token)
    if payload.get("code") != 0:
        raise RuntimeError("Feishu message-history request rejected")
    messages = payload.get("data", {}).get("items", []) or []
    results = [classify(m) for m in messages]
    types = Counter(str(m.get("msg_type", "unknown")) for m in messages)
    routes = Counter(x["task_type"] for x in results)
    reasons = Counter(x["classification_reason"] for x in results)
    print("dry_run=success")
    print(f"messages_read={len(messages)}")
    print("message_types=" + json.dumps(types, sort_keys=True))
    print("classification_counts=" + json.dumps(routes, sort_keys=True))
    print("classification_reasons=" + json.dumps(reasons, sort_keys=True))
    print("side_effects=none")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"dry_run=failed error={type(exc).__name__}")
        raise SystemExit(1)
