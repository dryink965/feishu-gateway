#!/usr/bin/env python3
"""Pure state machine for the legacy two-question Feishu course intake lane.

This module has no network, GitHub, or Feishu side effects. It preserves the
existing user protocol so a future Gateway adapter can be tested independently
before any production polling cutover.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

AUTO_PATTERN = re.compile(r"^[#＃]$")
MEDIA_EXTS = {".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus",
              ".mp4", ".mov", ".mkv", ".webm"}

Q1_HINT = (
    "格式没认出来。请回复【课程名 讲次名】（用空格隔开，两部分都要有；"
    "不确定的部分用 # 代替）；或只发一个 # 全部自动取名。"
)
Q2_TEXT = (
    "已记录：课程《{course}》讲次《{lecture}》。\n"
    "请回复本讲的标题；不确定就回复 # 自动取名。"
)
RUN_TEXT = (
    "🚀 开跑：课程《{course}》讲次《{lecture}》标题《{title}》。\n"
    "预计几十分钟（长的录音更久）；完成或失败我都会在这里回复你。"
)
DISPATCH_FAIL_TEXT = "⚠️ 开跑失败（系统原因），请稍后再发一次链接或录音。"


def is_auto(text: str) -> bool:
    return bool(AUTO_PATTERN.fullmatch(text.strip()))


def find_bilibili_url(text: str) -> str | None:
    for candidate in re.findall(r"https?://[^\s\"'<>【】（）()]+", text):
        host = (urlparse(candidate).hostname or "").lower()
        if host == "bilibili.com" or host.endswith(".bilibili.com") or host == "b23.tv":
            return candidate
    return None


def parse_course_lecture(text: str) -> tuple[str, str] | None:
    tokens = [token for token in re.split(r"\s+", text.strip()) if token]
    if len(tokens) == 1 and is_auto(tokens[0]):
        return "", ""
    if len(tokens) != 2:
        return None
    values = []
    for token in tokens:
        if is_auto(token):
            values.append("")
        elif token in {".", ".."} or "/" in token or "\\" in token:
            return None
        else:
            values.append(token)
    return values[0], values[1]


def effective_names(pending: dict[str, Any]) -> tuple[str, str]:
    default_course = "bilibili-import" if pending["kind"] == "bilibili" else "飞书录音"
    return pending.get("course") or default_course, pending.get("lecture") or "（自动）"


def start_from_message(message: dict[str, Any], content: dict[str, Any]) -> dict[str, Any] | None:
    """Return a new pending source for a Bilibili link or supported recording."""
    message_id = str(message.get("message_id", ""))
    msg_type = str(message.get("msg_type", ""))
    if not message_id:
        return None
    if msg_type == "text":
        url = find_bilibili_url(str(content.get("text", "") or ""))
        if url:
            return {"stage": "q1", "kind": "bilibili", "bilibili_url": url,
                    "source_message_id": message_id}
    if msg_type == "file":
        file_name = str(content.get("file_name", "") or "")
        file_key = str(content.get("file_key", "") or "")
        if Path(file_name).suffix.lower() in MEDIA_EXTS and file_key:
            return {"stage": "q1", "kind": "recording", "file_message_id": message_id,
                    "file_key": file_key, "file_name": file_name,
                    "source_message_id": message_id}
    return None


def transition(pending: dict[str, Any] | None, message: dict[str, Any],
               content: dict[str, Any]) -> dict[str, Any]:
    """Apply one user message. Returns pending/reply/dispatch/action."""
    new_source = start_from_message(message, content)
    if new_source is not None:
        return {
            "action": "ask_course_lecture",
            "pending": new_source,
            "reply": (
                "✅ 已收到新的" if pending else "✅ 已收到"
            ) + ("B站链接" if new_source["kind"] == "bilibili"
                 else f"录音《{new_source['file_name']}》")
            + "。\n请回复【课程名 讲次名】（用空格隔开，例如：微分几何 第02讲）。\n"
              "哪一部分不确定，就用 # 代替（只发一个 # 就是全部自动取名）。",
        }

    if not pending or message.get("msg_type") != "text":
        return {"action": "ignore", "pending": pending, "reply": None}

    text = str(content.get("text", "") or "").strip()
    if pending.get("stage") == "q1":
        parsed = parse_course_lecture(text)
        if parsed is None:
            return {"action": "ask_course_lecture_again", "pending": pending, "reply": Q1_HINT}
        updated = dict(pending, course=parsed[0], lecture=parsed[1], stage="q2")
        course, lecture = effective_names(updated)
        return {
            "action": "ask_title",
            "pending": updated,
            "reply": Q2_TEXT.format(
                course=course if updated.get("course") else "自动",
                lecture=lecture if updated.get("lecture") else "自动",
            ),
        }

    if pending.get("stage") == "q2":
        title = "" if is_auto(text) else text
        course, lecture = effective_names(pending)
        inputs = {
            "course": pending.get("course", ""),
            "lecture": pending.get("lecture", ""),
            "course_name": "",
            "lecture_title": title,
        }
        if pending.get("kind") == "bilibili":
            inputs["bilibili_url"] = pending["bilibili_url"]
        else:
            inputs.update({
                "feishu_message_id": pending["file_message_id"],
                "feishu_file_key": pending["file_key"],
                "feishu_file_name": pending["file_name"],
            })
        return {
            "action": "dispatch_course_notes",
            "pending": None,
            "dispatch": {"workflow": "course-notes-bilibili.yml", "ref": "main", "inputs": inputs},
            "reply": RUN_TEXT.format(course=course, lecture=lecture, title=title or "（自动取名）"),
        }

    return {"action": "ignore", "pending": pending, "reply": None}


def dispatch_failure_reply() -> str:
    return DISPATCH_FAIL_TEXT
