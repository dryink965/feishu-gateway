#!/usr/bin/env python3
"""GitHub Contents API storage with optimistic concurrency for private state."""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from typing import Any


class ContentsAPIError(RuntimeError):
    pass


class GitHubContents:
    def __init__(self, token: str, repository: str, branch: str = "book-inbox", opener=None):
        if not token or "/" not in repository:
            raise ValueError("token and owner/repository are required")
        self.token = token
        self.repository = repository
        self.branch = branch
        self._open = opener or urllib.request.urlopen

    def _request(self, method: str, path: str, payload: dict | None = None) -> tuple[int, dict[str, Any]]:
        url = f"https://api.github.com/repos/{self.repository}/contents/{path}"
        if method == "GET":
            url += "?ref=" + self.branch
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            url, data=data, method=method,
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
                raw = response.read().decode("utf-8")
                return response.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            try:
                body = json.loads(exc.read().decode("utf-8"))
            except Exception:
                body = {}
            return exc.code, body
        except Exception as exc:
            raise ContentsAPIError(f"GitHub Contents API transport failed: {type(exc).__name__}") from exc

    def read_json(self, path: str) -> tuple[dict[str, Any] | None, str | None]:
        status, data = self._request("GET", path)
        if status == 404:
            return None, None
        if status != 200:
            raise ContentsAPIError(f"GitHub state read failed: HTTP {status}")
        try:
            content = base64.b64decode(data["content"]).decode("utf-8")
            value = json.loads(content)
        except Exception as exc:
            raise ContentsAPIError("GitHub state file is not valid base64 JSON") from exc
        if not isinstance(value, dict):
            raise ContentsAPIError("GitHub state root must be a JSON object")
        return value, str(data["sha"])

    def write_json(self, path: str, value: dict[str, Any], *, expected_sha: str | None,
                   message: str = "ci: update Feishu Gateway inbox state [skip ci]") -> str:
        payload = {
            "message": message,
            "content": base64.b64encode(
                (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
            ).decode("ascii"),
            "branch": self.branch,
        }
        if expected_sha:
            payload["sha"] = expected_sha
        status, data = self._request("PUT", path, payload)
        if status in (409, 422):
            raise ContentsAPIError("Gateway state write conflict; refresh and reconcile, do not overwrite")
        if status not in (200, 201):
            raise ContentsAPIError(f"GitHub state write failed: HTTP {status}")
        return str((data.get("commit") or {}).get("sha") or "")
