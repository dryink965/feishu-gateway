import unittest

from scripts.gateway_scan_once import build_pdf_task, safe_book_id


class GatewayPdfTaskTests(unittest.TestCase):
    def test_safe_book_id_uses_filename_stem(self):
        self.assertEqual(safe_book_id("Rudin PMA 3e.pdf", "a" * 64), "rudin-pma-3e")

    def test_safe_book_id_uses_deterministic_fallback(self):
        self.assertEqual(safe_book_id("x.pdf", "12345678" + "a" * 56), "book-12345678")

    def test_builds_task_only_for_classified_pdf_file(self):
        message = {"message_id": "om_test", "msg_type": "file"}
        envelope = {"task_type": "textbook", "idempotency_key": "a" * 64}
        content = {"file_name": "Rudin.pdf", "file_key": "file-key"}
        task = build_pdf_task(message, envelope, content)
        self.assertEqual(task["task_id"], "a" * 64)
        self.assertEqual(task["book_id"], "rudin")
        self.assertEqual(task["task_type"], "textbook_pdf")
        self.assertEqual(task["file_key"], "file-key")

    def test_does_not_build_task_for_legacy_or_non_pdf(self):
        message = {"message_id": "m", "msg_type": "file"}
        content = {"file_name": "lecture.mp4", "file_key": "k"}
        self.assertIsNone(build_pdf_task(message, {"task_type": "legacy", "idempotency_key": "a" * 64}, content))
        self.assertIsNone(build_pdf_task(message, {"task_type": "textbook", "idempotency_key": "a" * 64}, content))
        self.assertIsNone(build_pdf_task({"message_id": "m", "msg_type": "text"}, {"task_type": "textbook", "idempotency_key": "a" * 64}, {"file_name": "book.pdf", "file_key": "k"}))

    def test_rejects_invalid_idempotency_key(self):
        with self.assertRaises(ValueError):
            build_pdf_task({"message_id": "m", "msg_type": "file"},
                           {"task_type": "textbook", "idempotency_key": "bad"},
                           {"file_name": "book.pdf", "file_key": "k"})


if __name__ == "__main__":
    unittest.main()
