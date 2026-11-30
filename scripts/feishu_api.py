#!/usr/bin/env python3
"""Small, dependency-free Feishu IM API client used by Gateway."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any


class FeishuAPIError(RuntimeError):
    pass


class FeishuClient:
    def __init__(self, app_id: str, app_secret: str, opener=None):
        self.app_id = app_id
        self.app_secret = app_secret
        self.token = ""
        self._open = opener or urllib.request.urlopen

    def _json(self, url: str, *, method: str = "GET", body: dict | None = None) -> dict[str, Any]:
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self._open(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise FeishuAPIError(f"Feishu HTTP request failed: {type(exc).__name__}") from exc
        if not isinstance(payload, dict):
            raise FeishuAPIError("Feishu returned an invalid JSON object")
        if payload.get("code") != 0:
            raise FeishuAPIError(f"Feishu API rejected request: code={payload.get('code')}")
        return payload

    def authenticate(self) -> None:
        payload = self._json(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            method="POST",
            body={"app_id": self.app_id, "app_secret": self.app_secret},
        )
        token = payload.get("tenant_access_token")
        if not token:
            raise FeishuAPIError("Feishu authentication response omitted access token")
        self.token = str(token)

    def list_messages(
        self,
        chat_id: str,
        *,
        start_time_ms: str | None = None,
        page_size: int = 50,
        max_pages: int = 10,
        sort_type: str = "ByCreateTimeAsc",
    ) -> list[dict[str, Any]]:
        if not chat_id:
            raise ValueError("chat_id is required")
        if not self.token:
            raise FeishuAPIError("authenticate before listing messages")
        if not 1 <= page_size <= 50 or max_pages < 1:
            raise ValueError("invalid pagination limits")
        params: dict[str, str] = {
            "container_id_type": "chat",
            "container_id": chat_id,
            "sort_type": sort_type,
            "page_size": str(page_size),
        }
        if start_time_ms:
            # Feishu start_time is seconds; message create_time is milliseconds.
            params["start_time"] = str(max(0, int(start_time_ms) // 1000))
        output: list[dict[str, Any]] = []
        page_token = ""
        seen_tokens: set[str] = set()
        for page_index in range(max_pages):
            query = dict(params)
            if page_token:
                query["page_token"] = page_token
            url = "https://open.feishu.cn/open-apis/im/v1/messages?" + urllib.parse.urlencode(query)
            payload = self._json(url)
            data = payload.get("data") or {}
            items = data.get("items") or []
            if not isinstance(items, list):
                raise FeishuAPIError("Feishu message page has invalid items")
            output.extend(item for item in items if isinstance(item, dict))
            if not data.get("has_more"):
                break
            if page_index == max_pages - 1:
                raise FeishuAPIError("pagination cap reached; refusing to treat an incomplete batch as complete")
            next_token = str(data.get("page_token") or "")
            if not next_token or next_token in seen_tokens:
                raise FeishuAPIError("Feishu pagination token missing or repeated")
            seen_tokens.add(next_token)
            page_token = next_token
        return output
