import unittest

from scripts.gateway_scan_once import message_content, validated_message_timestamp


class GatewayScanValidationTests(unittest.TestCase):
    def test_message_content_accepts_dict_and_json(self):
        self.assertEqual(message_content({"body": {"content": {"file_name": "book.pdf"}}}), {"file_name": "book.pdf"})
        self.assertEqual(message_content({"body": {"content": "{\"text\": \"hello\"}"}}), {"text": "hello"})

    def test_message_content_rejects_malformed_body_safely(self):
        self.assertEqual(message_content({"body": None}), {})
        self.assertEqual(message_content({"body": {"content": "not-json"}}), {})
        self.assertEqual(message_content({"body": {"content": "[]"}}), {})

    def test_validated_timestamp_requires_identifiers(self):
        with self.assertRaises(ValueError):
            validated_message_timestamp({"chat_id": "c", "create_time": "1700000000000"})
        with self.assertRaises(ValueError):
            validated_message_timestamp({"message_id": "m", "create_time": "1700000000000"})

    def test_validated_timestamp_rejects_invalid_or_missing_time(self):
        base = {"message_id": "m", "chat_id": "c"}
        for value in (None, "", "bad", "0", "-1"):
            item = dict(base)
            if value is not None:
                item["create_time"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                validated_message_timestamp(item)

    def test_validated_timestamp_returns_integer(self):
        self.assertEqual(
            validated_message_timestamp({"message_id": "m", "chat_id": "c", "create_time": "1700000000123"}),
            1700000000123,
        )


if __name__ == "__main__":
    unittest.main()
