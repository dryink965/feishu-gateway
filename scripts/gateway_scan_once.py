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

try:  # package import for tests
    from .classify_message import classify
    from .feishu_api import FeishuClient
    from .gateway_state import (
        advance_watermark, empty_state, feishu_start_time_seconds, record_message,
    )
    from .github_contents import GitHubContents
except ImportError:  # direct script execution in GitHub Actions
    from classify_message import classify
    from feishu_api import FeishuClient
    from gateway_state import (
        advance_watermark, empty_state, feishu_start_time_seconds, record_message,
    )
    from github_contents import GitHubContents

PRIVATE_REPO = "dryink965/textbook-translation-automation"
STATE_BRANCH = "book-inbox"
GATEWAY_STATE_PATH = "incoming/gateway_state.json"
MAX_PAGES = 10
TASKS_DIR = ".gateway/tasks"


def safe_book_id(file_name: str, fallback: str) -> str:
    stem = file_name.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
    slug = "".join(ch if ch.isalnum() else "-" for ch in stem)
    while "--" in slug:
        slug = slug.replace("--", "-")
    slug = slug.strip("-")
    if 2 <= len(slug) <= 60:
        return slug
    return "book-" + fallback[:8]


def build_pdf_task(message: dict, envelope: dict, content: dict) -> dict | None:
    file_name = str(content.get("file_name", "")).strip()
    file_key = str(content.get("file_key", "")).strip()
    if (envelope.get("task_type") != "textbook" or message.get("msg_type") != "file"
            or not file_name.lower().endswith(".pdf") or not file_key):
        return None
    idem = str(envelope.get("idempotency_key", ""))
    if len(idem) != 64 or any(ch not in "0123456789abcdef" for ch in idem):
        raise ValueError("invalid idempotency key for PDF task")
    return {
        "schema_version": 1,
        "task_id": idem,
        "idempotency_key": idem,
        "task_type": "textbook_pdf",
        "book_id": safe_book_id(file_name, idem),
        "message_id": str(message["message_id"]),
        "file_key": file_key,
        "file_name": file_name[:240],
    }


def message_content(message: dict) -> dict:
    body = message.get("body")
    if not isinstance(body, dict):
        return {}
    raw = body.get("content", "{}")
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def validated_message_timestamp(message: dict) -> int:
    """Reject malformed source records before they can affect the watermark."""
    if not str(message.get("message_id", "")).strip():
        raise ValueError("Feishu message omitted message_id")
    if not str(message.get("chat_id", "")).strip():
        raise ValueError("Feishu message omitted chat_id")
    try:
        timestamp = int(message["create_time"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Feishu message has invalid create_time") from exc
    if timestamp <= 0:
        raise ValueError("Feishu message has non-positive create_time")
    return timestamp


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
    pdf_tasks: dict[str, dict] = {}
    # Validate the entire batch before mutating local state. A malformed item
    # must not be silently skipped while the watermark advances past it.
    for message in messages:
        validated_message_timestamp(message)
    for message in sorted(messages, key=validated_message_timestamp):
        sender = message.get("sender") or {}
        if sender.get("sender_type") != "user":
            continue
        envelope = classify(message)
        route = envelope["task_type"]
        route_counts[route] = route_counts.get(route, 0) + 1
        content = message_content(message)
        if record_message(
            state, chat_id, str(message["message_id"]),
            str(validated_message_timestamp(message)), envelope,
            source={
                "message_id": str(message.get("message_id", "")),
                "msg_type": str(message.get("msg_type", "")),
                "file_key": str(content.get("file_key", "")),
                "file_name": str(content.get("file_name", "")),
            },
        ):
            new_count += 1
        pdf_task = build_pdf_task(message, envelope, content)
        if pdf_task:
            pdf_tasks[pdf_task["task_id"]] = pdf_task

    # Register immutable PDF task envelopes in the private repository. The
    # dedicated push-triggered workflow watches only .gateway/tasks/*.json.
    registered_tasks = 0
    for task_id, task in pdf_tasks.items():
        task_path = f"{TASKS_DIR}/{task_id}.json"
        existing, existing_sha = storage.read_json(task_path)
        if existing is None:
            storage.write_json(
                task_path, task, expected_sha=None,
                message="Gateway: register Feishu textbook PDF task",
            )
            registered_tasks += 1
        elif existing.get("idempotency_key") != task_id:
            raise RuntimeError("Gateway task path collision; refusing overwrite")


    previous_watermark = str(state.get("last_create_time", "0"))
    advance_watermark(state, messages)
    changed = bool(new_count) or state_sha is None or str(state.get("last_create_time", "0")) != previous_watermark
    commit_sha = ""
    if changed:
        from datetime import datetime, timezone
        state["updated_at"] = datetime.now(timezone.utc).isoformat()
        commit_sha = storage.write_json(GATEWAY_STATE_PATH, state, expected_sha=state_sha)

    print("scan=success")
    print(f"messages_fetched={len(messages)}")
    print(f"new_user_messages_recorded={new_count}")
    print(f"textbook_pdf_tasks_registered={registered_tasks}")
    print(f"watermark_ms={state['last_create_time']}")
    print("classification_counts=" + json.dumps(route_counts, sort_keys=True))
    print(f"state_commit_sha={commit_sha or 'unchanged'}")
    print("side_effects=private_state_write_only")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"scan=failed error={type(exc).__name__}")
        raise SystemExit(1)
