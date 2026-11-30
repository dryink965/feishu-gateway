#!/usr/bin/env python3
"""Allowlisted GitHub Actions workflow_dispatch client.

This adapter intentionally supports only the known textbook Runner workflows.
It never dispatches the legacy course-intake poller or any arbitrary workflow.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

TEXTBOOK_RUNNER = "dryink965/textbook-translation-runner"
ALLOWED_WORKFLOWS = {
    "translate-initial.yml": {"book_id", "chapter", "max_chunks", "max_tokens"},
    "review-translation.yml": {"book_id", "chapter", "max_items", "max_tokens"},
    "build-pdf.yml": {"book_id", "build_scope", "allow_missing_chars"},
    "validate-chatgpt-translation.yml": {
        "book_id", "chapter_id", "translation_path", "content_sha256",
        "content_commit_sha", "source_commit_sha", "task_id",
        "idempotency_key", "generator", "generated_at",
    },
}
BOOK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,59}$")


class GitHubDispatchError(RuntimeError):
    pass


class GitHubActions:
    def __init__(self, token: str, opener=None):
        if not token:
            raise ValueError("GitHub token is required")
        self.token = token
        self._open = opener or urllib.request.urlopen

    def dispatch_textbook_workflow(
        self,
        workflow: str,
        *,
        ref: str = "main",
        inputs: dict[str, str] | None = None,
    ) -> None:
        if workflow not in ALLOWED_WORKFLOWS:
            raise ValueError("workflow is not allowlisted")
        if ref != "main":
            raise ValueError("textbook Runner dispatch is restricted to main")
        values = inputs or {}
        allowed = ALLOWED_WORKFLOWS[workflow]
        if set(values) - allowed:
            raise ValueError("workflow inputs contain unsupported fields")
        if "book_id" in values and not BOOK_ID_RE.fullmatch(str(values["book_id"])):
            raise ValueError("invalid book_id")
        if workflow == "build-pdf.yml" and values.get("build_scope", "test") not in {"test", "full"}:
            raise ValueError("invalid build_scope")
        if workflow == "validate-chatgpt-translation.yml":
            missing = allowed - set(values)
            if missing:
                raise ValueError("handoff validation is missing required inputs")
            if not re.fullmatch(r"[a-f0-9]{64}", str(values["content_sha256"])):
                raise ValueError("invalid content_sha256")
        url = f"https://api.github.com/repos/{TEXTBOOK_RUNNER}/actions/workflows/{workflow}/dispatches"
        body = json.dumps({"ref": ref, "inputs": {k: str(v) for k, v in values.items()}}).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "feishu-gateway",
            },
        )
        try:
            with self._open(request, timeout=30) as response:
                status = response.status
                response.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
        except Exception as exc:
            raise GitHubDispatchError(f"workflow dispatch transport failed: {type(exc).__name__}") from exc
        if status != 204:
            raise GitHubDispatchError(f"workflow dispatch rejected: HTTP {status}")
