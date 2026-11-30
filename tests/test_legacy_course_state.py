import unittest

from scripts.legacy_course_state import migrate_legacy_state


class LegacyCourseStateMigrationTests(unittest.TestCase):
    def test_migrates_idle_state_without_changing_watermark(self):
        old = {"chat_id": "chat", "last_create_time": "1796045847450",
               "pending": None, "updated_at": "2026-11-30T14:19:58Z"}
        new = migrate_legacy_state(old)
        self.assertEqual(new["chat_id"], "chat")
        self.assertEqual(new["last_create_time"], "1796045847450")
        self.assertIsNone(new["pending"])
        self.assertEqual(new["migration"]["status"], "snapshot")

    def test_preserves_q1_pending_recording(self):
        pending = {"stage": "q1", "kind": "recording", "file_message_id": "m",
                   "file_key": "k", "file_name": "lesson.mp3", "asked_at": "now"}
        new = migrate_legacy_state({"chat_id": "chat", "last_create_time": "123",
                                    "pending": pending})
        self.assertEqual(new["pending"], pending)
        self.assertIsNot(new["pending"], pending)

    def test_preserves_q2_pending_bilibili(self):
        pending = {"stage": "q2", "kind": "bilibili", "bilibili_url": "https://b23.tv/abc",
                   "course": "数学", "lecture": "第1讲"}
        new = migrate_legacy_state({"chat_id": "chat", "last_create_time": None,
                                    "pending": pending})
        self.assertEqual(new["pending"], pending)

    def test_rejects_invalid_watermark(self):
        with self.assertRaises(ValueError):
            migrate_legacy_state({"chat_id": "chat", "last_create_time": "bad", "pending": None})

    def test_rejects_incomplete_pending(self):
        with self.assertRaises(ValueError):
            migrate_legacy_state({"chat_id": "chat", "pending": {
                "stage": "q1", "kind": "recording", "file_key": "k"}})

    def test_rejects_unknown_pending_stage(self):
        with self.assertRaises(ValueError):
            migrate_legacy_state({"chat_id": "chat", "pending": {
                "stage": "done", "kind": "bilibili", "bilibili_url": "https://b23.tv/x"}})


if __name__ == "__main__":
    unittest.main()
