import json
import unittest
from urllib.parse import parse_qs, urlparse

from scripts.feishu_api import FeishuAPIError, FeishuClient


class FakeResponse:
    def __init__(self, value):
        self.value = value
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return json.dumps(self.value).encode()


class FeishuPaginationTests(unittest.TestCase):
    def test_paginates_and_uses_next_page_token(self):
        calls = []
        pages = [
            {"code": 0, "data": {"items": [{"message_id": "a"}], "has_more": True, "page_token": "next"}},
            {"code": 0, "data": {"items": [{"message_id": "b"}], "has_more": False}},
        ]
        def opener(request, timeout=30):
            calls.append(request.full_url)
            return FakeResponse(pages.pop(0))
        client = FeishuClient("id", "secret", opener=opener)
        client.token = "token"
        messages = client.list_messages("chat", start_time_ms="1700000123456")
        self.assertEqual([m["message_id"] for m in messages], ["a", "b"])
        first = parse_qs(urlparse(calls[0]).query)
        second = parse_qs(urlparse(calls[1]).query)
        self.assertEqual(first["start_time"], ["1700000123"])
        self.assertEqual(second["page_token"], ["next"])

    def test_caps_pages(self):
        calls = []
        def opener(request, timeout=30):
            calls.append(request.full_url)
            return FakeResponse({"code": 0, "data": {"items": [], "has_more": True, "page_token": f"p{len(calls)}"}})
        client = FeishuClient("id", "secret", opener=opener)
        client.token = "token"
        with self.assertRaises(FeishuAPIError):
            client.list_messages("chat", max_pages=3)
        self.assertEqual(len(calls), 3)

    def test_repeated_page_token_fails_closed(self):
        def opener(request, timeout=30):
            return FakeResponse({"code": 0, "data": {"items": [], "has_more": True, "page_token": "same"}})
        client = FeishuClient("id", "secret", opener=opener)
        client.token = "token"
        with self.assertRaises(FeishuAPIError):
            client.list_messages("chat", max_pages=4)

    def test_requires_authentication(self):
        with self.assertRaises(FeishuAPIError):
            FeishuClient("id", "secret", opener=lambda *a, **k: None).list_messages("chat")

    def test_rejects_bad_limits(self):
        client = FeishuClient("id", "secret")
        client.token = "token"
        with self.assertRaises(ValueError):
            client.list_messages("chat", page_size=100)


if __name__ == "__main__":
    unittest.main()
