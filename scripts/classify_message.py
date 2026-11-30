#!/usr/bin/env python3
"""Deterministic, side-effect-free Feishu message classifier for Gateway.

Input is a single Feishu message JSON object on stdin. Output is a sanitized
task envelope; message text, attachment names and file keys are never emitted.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from typing import Any


TEXTBOOK_TERMS = ("教材", "课本", "翻译", "译文", "章节", "定理", "证明")
LEGACY_TERMS = ("讲义", "课程笔记", "课堂", "录课", "课程视频", "b站", "bilibili")
PDF_SUFFIX = ".pdf"
VIDEO_SUFFIXES = (".mp4", ".mov", ".mkv", ".webm")
AUDIO_SUFFIXES = (".mp3", ".m4a", ".wav", ".aac", ".flac")


def _content(message: dict[str, Any]) -> dict[str, Any]:
    raw = message.get("body", {}).get("content", "{}")
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def _text(message: dict[str, Any], content: dict[str, Any]) -> str:
    parts = [content.get("text", "")]
    # Post messages may contain rich-text blocks; extract only text for routing.
    for paragraph in content.get("content", []) if isinstance(content.get("content"), list) else []:
        if isinstance(paragraph, list):
            parts.extend(x.get("text", "") for x in paragraph if isinstance(x, dict))
    return " ".join(str(x) for x in parts if x).strip().lower()


def classify(message: dict[str, Any]) -> dict[str, Any]:
    message_id = str(message.get("message_id", "")).strip()
    chat_id = str(message.get("chat_id", "")).strip()
    if not message_id or not chat_id:
        raise ValueError("message_id and chat_id are required")

    msg_type = str(message.get("msg_type", "")).lower()
    content = _content(message)
    text = _text(message, content)

    file_name = str(content.get("file_name", "")).strip().lower()
    file_type = str(content.get("file_type", "")).strip().lower()
    attachment = msg_type in {"file", "media", "audio", "video"} or bool(file_name)
    suffix = file_name.rsplit(".", 1)[-1] if "." in file_name else ""
    is_pdf = suffix == "pdf" or file_type == "pdf"
    is_video = suffix in {x.lstrip(".") for x in VIDEO_SUFFIXES} or msg_type == "video"
    is_audio = suffix in {x.lstrip(".") for x in AUDIO_SUFFIXES} or msg_type == "audio"
    has_textbook_intent = any(term in text for term in TEXTBOOK_TERMS)
    has_legacy_intent = any(term in text for term in LEGACY_TERMS)
    has_bilibili = "bilibili.com" in text or "b23.tv" in text

    if has_textbook_intent and has_legacy_intent:
        task_type, reason = "unknown", "conflicting_explicit_intent"
    elif is_pdf and not has_legacy_intent:
        task_type, reason = "textbook", "pdf_attachment"
    elif is_pdf and has_legacy_intent:
        task_type, reason = "unknown", "pdf_with_legacy_intent"
    elif (is_video or is_audio or has_bilibili) and not has_textbook_intent:
        task_type, reason = "legacy", "media_or_bilibili"
    elif has_textbook_intent and not has_legacy_intent:
        task_type, reason = "textbook", "explicit_textbook_intent"
    elif has_legacy_intent and not has_textbook_intent:
        task_type, reason = "legacy", "explicit_legacy_intent"
    elif attachment:
        task_type, reason = "unknown", "unrecognized_attachment"
    else:
        task_type, reason = "unknown", "insufficient_intent"

    target = {
        "textbook": "textbook-translation-runner",
        "legacy": "pipeline-runner",
        "unknown": None,
    }[task_type]
    idem = hashlib.sha256(f"feishu:{chat_id}:{message_id}".encode()).hexdigest()
    task_id = "task-" + idem[:24]
    return {
        "schema_version": "0.1",
        "task_id": task_id,
        "idempotency_key": idem,
        "source": {"platform": "feishu", "message_id_hash": hashlib.sha256(message_id.encode()).hexdigest()},
        "task_type": task_type,
        "target_runner": target,
        "status": "classified" if target else "needs_clarification",
        "classification_reason": reason,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "attachment_present": attachment,
    }


def main() -> int:
    try:
        message = json.load(sys.stdin)
        if not isinstance(message, dict):
            raise ValueError("input must be a JSON object")
        print(json.dumps(classify(message), ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)[:120]}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
