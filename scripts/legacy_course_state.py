#!/usr/bin/env python3
"""Migration helpers for moving legacy course conversation state to Gateway.

The legacy source of truth remains incoming/feishu_course_state.json in the
private course-notes-inbox repository. This module only transforms a snapshot;
it performs no network calls and never writes either repository.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

SCHEMA_VERSION = 1
VALID_STAGES = {"q1", "q2"}
VALID_KINDS = {"bilibili", "recording"}


def migrate_legacy_state(legacy: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(legacy, dict):
        raise ValueError("legacy course state must be an object")
    chat_id = str(legacy.get("chat_id", "")).strip()
    if not chat_id:
        raise ValueError("legacy course state has no chat_id")
    watermark = legacy.get("last_create_time")
    if watermark is not None:
        try:
            if int(watermark) < 0:
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("legacy course watermark is invalid") from None

    pending = legacy.get("pending")
    if pending is not None:
        if not isinstance(pending, dict):
            raise ValueError("legacy pending state must be an object or null")
        if pending.get("stage") not in VALID_STAGES or pending.get("kind") not in VALID_KINDS:
            raise ValueError("legacy pending state has unsupported stage or kind")
        required = ({"bilibili_url"} if pending["kind"] == "bilibili" else
                    {"file_message_id", "file_key", "file_name"})
        if not required.issubset(pending):
            raise ValueError("legacy pending source is incomplete")

    # Preserve the full pending payload and watermark exactly. The new file is
    # deliberately separate; cutover code must be exclusive before activation.
    return {
        "schema_version": SCHEMA_VERSION,
        "chat_id": chat_id,
        "last_create_time": None if watermark is None else str(watermark),
        "pending": deepcopy(pending),
        "updated_at": legacy.get("updated_at"),
        "migration": {"source": "incoming/feishu_course_state.json", "status": "snapshot"},
    }
