import json
import tempfile
import unittest
from pathlib import Path

from scripts.gateway_state import (
    advance_watermark, empty_state, feishu_start_time_seconds, load_state, message_key,
    record_message, save_state_atomic,
)


class GatewayStateTests(unittest.TestCase):
    def setUp(self):
        self.chat = "chat-secret"
        self.state = empty_state(__import__("hashlib").sha256(self.chat.encode()).hexdigest())
        self.task = {"task_id": "task-abc", "task_type": "textbook", "status": "classified"}

    def test_message_key_is_stable_and_hashed(self):
        key = message_key(self.chat, "message-1")
        self.assertEqual(key, message_key(self.chat, "message-1"))
        self.assertNotIn("message-1", key)

    def test_record_is_idempotent(self):
        self.assertTrue(record_message(self.state, self.chat, "m1", "100", self.task))
        self.assertFalse(record_message(self.state, self.chat, "m1", "100", self.task))
        self.assertEqual(len(self.state["processed"]), 1)

    def test_watermark_advances_monotonically(self):
        advance_watermark(self.state, [{"create_time": "300"}, {"create_time": "200"}])
        advance_watermark(self.state, [{"create_time": "250"}])
        self.assertEqual(self.state["last_create_time"], "300")

    def test_state_roundtrip_and_chat_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gateway_state.json"
            record_message(self.state, self.chat, "m1", "100", self.task)
            save_state_atomic(path, self.state)
            loaded = load_state(path, self.chat)
            self.assertEqual(loaded["processed"], self.state["processed"])
            with self.assertRaises(ValueError):
                load_state(path, "another-chat")

    def test_start_time_uses_overlap_window(self):
        self.state["last_create_time"] = "1700000123456"
        self.assertEqual(feishu_start_time_seconds(self.state), "1700000063")
        self.assertIsNone(feishu_start_time_seconds(empty_state("x")))

    def test_source_metadata_is_private_and_allowlisted(self):
        record_message(
            self.state, self.chat, "m-source", "200", self.task,
            source={"message_id": "m-source", "file_key": "key-secret", "file_name": "book.pdf", "unexpected": "drop"},
        )
        item = next(iter(self.state["processed"].values()))
        self.assertEqual(item["source"]["message_id"], "m-source")
        self.assertEqual(item["source"]["file_key"], "key-secret")
        self.assertNotIn("unexpected", item["source"])

    def test_watermark_empty_batch_does_not_change(self):
        advance_watermark(self.state, [])
        self.assertEqual(self.state["last_create_time"], "0")


if __name__ == "__main__":
    unittest.main()
