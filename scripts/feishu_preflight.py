#!/usr/bin/env python3
"""Read-only Feishu/GitHub preflight for the unified gateway.

This command authenticates with the Feishu app and reads a small page of the
configured bot chat history. It never downloads attachments, replies to users,
writes state, dispatches workflows, or prints message content.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def request_json(url: str, *, method: str = "GET", headers=None, body=None) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Do not emit response bodies; they may contain sensitive metadata.
        raise RuntimeError(f"HTTP {exc.code}") from None


def main() -> int:
    app_id = os.environ.get("FEISHU_APP_ID", "").strip()
    app_secret = os.environ.get("FEISHU_APP_SECRET", "").strip()
    state_file = Path(os.environ.get("FEISHU_STATE_FILE", ""))
    if not app_id or not app_secret:
        print("preflight failed: Feishu app credentials are not configured")
        return 2
    if not state_file.is_file():
        print("preflight failed: private Feishu state file is unavailable")
        return 2

    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
        chat_id = str(state.get("chat_id", "")).strip()
        if not chat_id:
            raise RuntimeError("chat_id missing in private state")
        auth = request_json(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            method="POST",
            headers={"Content-Type": "application/json"},
            body={"app_id": app_id, "app_secret": app_secret},
        )
        if auth.get("code") != 0 or not auth.get("tenant_access_token"):
            raise RuntimeError(f"Feishu auth rejected (code={auth.get('code', 'unknown')})")
        token = auth["tenant_access_token"]
        query = urllib.parse.urlencode({
            "container_id_type": "chat",
            "container_id": chat_id,
            "sort_type": "ByCreateTimeDesc",
            "page_size": "20",
        })
        payload = request_json(
            f"https://open.feishu.cn/open-apis/im/v1/messages?{query}",
            headers={"Authorization": f"Bearer {token}"},
        )
        if payload.get("code") != 0:
            raise RuntimeError(f"message read rejected (code={payload.get('code', 'unknown')})")
        items = payload.get("data", {}).get("items", []) or []
        counts: dict[str, int] = {}
        for item in items:
            kind = str(item.get("msg_type", "unknown"))
            counts[kind] = counts.get(kind, 0) + 1
        print("preflight succeeded: Feishu authentication and chat-history read are available")
        print(f"messages_read={len(items)}")
        print("message_type_counts=" + json.dumps(counts, sort_keys=True))
        print("side_effects=none")
        return 0
    except Exception as exc:
        print(f"preflight failed: {type(exc).__name__}: {str(exc)[:160]}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
