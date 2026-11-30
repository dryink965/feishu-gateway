import json
import unittest

from scripts.classify_message import classify


def msg(message_id="m-1", chat_id="c-1", msg_type="file", content=None):
    return {
        "message_id": message_id,
        "chat_id": chat_id,
        "msg_type": msg_type,
        "body": {"content": json.dumps(content or {}, ensure_ascii=False)},
    }


class ClassifierTests(unittest.TestCase):
    def test_pdf_routes_to_textbook(self):
        result = classify(msg(content={"file_name": "analysis.pdf"}))
        self.assertEqual(result["task_type"], "textbook")
        self.assertEqual(result["target_runner"], "textbook-translation-runner")

    def test_video_routes_to_legacy(self):
        result = classify(msg(content={"file_name": "lecture.mp4"}))
        self.assertEqual(result["task_type"], "legacy")
        self.assertEqual(result["target_runner"], "pipeline-runner")

    def test_bilibili_link_routes_to_legacy(self):
        result = classify(msg(msg_type="text", content={"text": "https://b23.tv/example"}))
        self.assertEqual(result["task_type"], "legacy")

    def test_conflicting_intent_needs_clarification(self):
        result = classify(msg(msg_type="text", content={"text": "教材翻译和课程笔记讲义"}))
        self.assertEqual(result["task_type"], "unknown")
        self.assertEqual(result["status"], "needs_clarification")

    def test_unrecognized_attachment_needs_clarification(self):
        result = classify(msg(content={"file_name": "data.zip"}))
        self.assertEqual(result["task_type"], "unknown")

    def test_idempotency_is_stable(self):
        first = classify(msg())
        second = classify(msg())
        self.assertEqual(first["idempotency_key"], second["idempotency_key"])
        self.assertEqual(first["task_id"], second["task_id"])

    def test_message_identifier_is_required(self):
        with self.assertRaises(ValueError):
            classify(msg(message_id=""))


if __name__ == "__main__":
    unittest.main()
