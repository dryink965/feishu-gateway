#!/usr/bin/env python3
"""Bounded, temporary Feishu PDF resource download with integrity metadata."""
from __future__ import annotations

import hashlib
import os
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

FEISHU_RESOURCE_URL = "https://open.feishu.cn/open-apis/im/v1/messages/{message_id}/resources/{file_key}?type=file"
MAX_PDF_BYTES = 200 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024


class FeishuFileError(RuntimeError):
    pass


@dataclass(frozen=True)
class DownloadedPDF:
    path: Path
    size_bytes: int
    sha256: str


def _validate_resource_id(value: str, label: str) -> str:
    value = str(value or "").strip()
    if not value or any(ch in value for ch in "/?#"):
        raise ValueError(f"invalid {label}")
    return value


def download_pdf_resource(
    token: str,
    message_id: str,
    file_key: str,
    destination_dir: Path,
    *,
    max_bytes: int = MAX_PDF_BYTES,
    opener=None,
) -> DownloadedPDF:
    """Download a PDF to a random temp file; caller owns cleanup and transfer."""
    if not token:
        raise ValueError("Feishu token is required")
    if max_bytes < 5:
        raise ValueError("max_bytes is too small")
    message_id = _validate_resource_id(message_id, "message_id")
    file_key = _validate_resource_id(file_key, "file_key")
    url = FEISHU_RESOURCE_URL.format(message_id=message_id, file_key=file_key)
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    open_url = opener or urllib.request.urlopen
    destination_dir.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="feishu-", suffix=".pdf.part", dir=str(destination_dir))
    path = Path(temp_name)
    digest = hashlib.sha256()
    total = 0
    header = b""
    try:
        with os.fdopen(fd, "wb") as output:
            try:
                response = open_url(request, timeout=120)
            except Exception as exc:
                raise FeishuFileError(f"Feishu resource download failed: {type(exc).__name__}") from exc
            with response:
                while True:
                    chunk = response.read(min(CHUNK_SIZE, max_bytes + 1 - total))
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise FeishuFileError("PDF exceeds configured size limit")
                    if len(header) < 5:
                        header += chunk[: 5 - len(header)]
                    digest.update(chunk)
                    output.write(chunk)
            if header != b"%PDF-":
                raise FeishuFileError("downloaded resource is not a PDF")
            output.flush()
            os.fsync(output.fileno())
        final_path = path.with_suffix("")
        os.replace(path, final_path)
        return DownloadedPDF(path=final_path, size_bytes=total, sha256=digest.hexdigest())
    except Exception:
        path.unlink(missing_ok=True)
        raise
