import tempfile
import unittest
from pathlib import Path

from scripts.feishu_files import FeishuFileError, download_pdf_resource


class FakeResponse:
    def __init__(self, payload, chunk_size=4):
        self.payload = payload
        self.chunk_size = chunk_size
        self.offset = 0
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, size=-1):
        if self.offset >= len(self.payload):
            return b""
        take = min(size, self.chunk_size)
        chunk = self.payload[self.offset:self.offset + take]
        self.offset += len(chunk)
        return chunk


class FeishuFileTests(unittest.TestCase):
    def test_downloads_pdf_and_returns_sha256(self):
        payload = b"%PDF-1.7\ncontent"
        with tempfile.TemporaryDirectory() as tmp:
            result = download_pdf_resource(
                "token", "message-1", "file-key", Path(tmp),
                opener=lambda request, timeout=120: FakeResponse(payload),
            )
            self.assertTrue(result.path.is_file())
            self.assertEqual(result.path.read_bytes(), payload)
            self.assertEqual(result.size_bytes, len(payload))
            self.assertEqual(len(result.sha256), 64)
            self.assertNotIn(".part", result.path.name)

    def test_rejects_non_pdf_and_cleans_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FeishuFileError):
                download_pdf_resource(
                    "token", "m", "f", Path(tmp),
                    opener=lambda *a, **k: FakeResponse(b"not-a-pdf"),
                )
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_enforces_size_limit_and_cleans_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FeishuFileError):
                download_pdf_resource(
                    "token", "m", "f", Path(tmp), max_bytes=8,
                    opener=lambda *a, **k: FakeResponse(b"%PDF-123456"),
                )
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_rejects_unsafe_resource_identifiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                download_pdf_resource("token", "../m", "f", Path(tmp), opener=lambda *a, **k: None)
            with self.assertRaises(ValueError):
                download_pdf_resource("token", "m", "../f", Path(tmp), opener=lambda *a, **k: None)

    def test_requires_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                download_pdf_resource("", "m", "f", Path(tmp))


if __name__ == "__main__":
    unittest.main()
