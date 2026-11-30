import unittest

from scripts.legacy_course_protocol import (
    dispatch_failure_reply, find_bilibili_url, parse_course_lecture, transition,
)


class LegacyCourseProtocolTests(unittest.TestCase):
    def test_bilibili_link_starts_q1(self):
        result = transition(None, {"message_id": "m1", "msg_type": "text"},
                            {"text": "请处理 https://www.bilibili.com/video/BV1234567890"})
        self.assertEqual(result["action"], "ask_course_lecture")
        self.assertEqual(result["pending"]["kind"], "bilibili")
        self.assertEqual(result["pending"]["stage"], "q1")

    def test_rejects_lookalike_bilibili_host(self):
        self.assertIsNone(find_bilibili_url("https://bilibili.com.evil.example/video/BV123"))
        self.assertIsNone(find_bilibili_url("https://notb23.tv/video"))

    def test_recording_starts_q1(self):
        result = transition(None, {"message_id": "m2", "msg_type": "file"},
                            {"file_name": "lecture.m4a", "file_key": "key"})
        self.assertEqual(result["pending"]["kind"], "recording")
        self.assertEqual(result["pending"]["file_key"], "key")

    def test_unsupported_file_is_ignored(self):
        result = transition(None, {"message_id": "m2", "msg_type": "file"},
                            {"file_name": "book.pdf", "file_key": "key"})
        self.assertEqual(result["action"], "ignore")

    def test_q1_parses_course_and_lecture_then_asks_title(self):
        pending = {"stage": "q1", "kind": "bilibili", "bilibili_url": "https://b23.tv/abc"}
        result = transition(pending, {"message_id": "m3", "msg_type": "text"},
                            {"text": "微分几何 第02讲"})
        self.assertEqual(result["action"], "ask_title")
        self.assertEqual(result["pending"]["course"], "微分几何")
        self.assertEqual(result["pending"]["lecture"], "第02讲")
        self.assertEqual(result["pending"]["stage"], "q2")

    def test_q1_hash_means_auto(self):
        pending = {"stage": "q1", "kind": "recording", "file_message_id": "m0",
                   "file_key": "f", "file_name": "x.mp3"}
        result = transition(pending, {"message_id": "m4", "msg_type": "text"}, {"text": "#"})
        self.assertEqual(result["pending"]["course"], "")
        self.assertEqual(result["pending"]["lecture"], "")

    def test_invalid_q1_keeps_pending(self):
        pending = {"stage": "q1", "kind": "bilibili", "bilibili_url": "https://b23.tv/abc"}
        result = transition(pending, {"message_id": "m5", "msg_type": "text"}, {"text": "only-one"})
        self.assertEqual(result["action"], "ask_course_lecture_again")
        self.assertEqual(result["pending"], pending)

    def test_q2_builds_bilibili_dispatch_and_clears_pending(self):
        pending = {"stage": "q2", "kind": "bilibili", "bilibili_url": "https://b23.tv/abc",
                   "course": "微分几何", "lecture": "第02讲"}
        result = transition(pending, {"message_id": "m6", "msg_type": "text"},
                            {"text": "空间曲线的曲率"})
        self.assertEqual(result["action"], "dispatch_course_notes")
        self.assertIsNone(result["pending"])
        self.assertEqual(result["dispatch"]["workflow"], "course-notes-bilibili.yml")
        self.assertEqual(result["dispatch"]["inputs"]["lecture_title"], "空间曲线的曲率")
        self.assertEqual(result["dispatch"]["inputs"]["bilibili_url"], "https://b23.tv/abc")

    def test_q2_builds_recording_dispatch(self):
        pending = {"stage": "q2", "kind": "recording", "file_message_id": "m0",
                   "file_key": "f", "file_name": "lesson.mp3", "course": "", "lecture": ""}
        result = transition(pending, {"message_id": "m7", "msg_type": "text"}, {"text": "#"})
        inputs = result["dispatch"]["inputs"]
        self.assertEqual(inputs["feishu_message_id"], "m0")
        self.assertEqual(inputs["feishu_file_key"], "f")
        self.assertEqual(inputs["lecture_title"], "")

    def test_new_source_overrides_existing_pending(self):
        pending = {"stage": "q2", "kind": "bilibili", "bilibili_url": "https://b23.tv/old"}
        result = transition(pending, {"message_id": "m8", "msg_type": "text"},
                            {"text": "https://b23.tv/new"})
        self.assertEqual(result["action"], "ask_course_lecture")
        self.assertIn("已收到新的", result["reply"])
        self.assertEqual(result["pending"]["bilibili_url"], "https://b23.tv/new")

    def test_parse_course_lecture_rejects_path_components(self):
        self.assertIsNone(parse_course_lecture("../ 第01讲"))
        self.assertIsNone(parse_course_lecture("课程 ../"))
        self.assertEqual(dispatch_failure_reply(), "⚠️ 开跑失败（系统原因），请稍后再发一次链接或录音。")


if __name__ == "__main__":
    unittest.main()
