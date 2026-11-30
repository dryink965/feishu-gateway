import base64
import json
import unittest

from scripts.github_contents import ContentsAPIError, GitHubContents


class Response:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self): return json.dumps(self.payload).encode()


class GitHubContentsTests(unittest.TestCase):
    def test_read_json_decodes_contents_and_sha(self):
        raw = json.dumps({"schema_version": 1}).encode()
        payload = {"content": base64.b64encode(raw).decode(), "sha": "blobsha"}
        client = GitHubContents("token", "owner/repo", opener=lambda *a, **k: Response(payload))
        value, sha = client.read_json("incoming/gateway_state.json")
        self.assertEqual(value, {"schema_version": 1})
        self.assertEqual(sha, "blobsha")

    def test_missing_file_returns_none(self):
        client = GitHubContents("token", "owner/repo", opener=lambda *a, **k: Response({}, 404))
        self.assertEqual(client.read_json("missing.json"), (None, None))

    def test_write_includes_expected_sha(self):
        captured = {}
        def opener(req, timeout=30):
            captured["body"] = json.loads(req.data)
            return Response({"commit": {"sha": "commit123"}}, 201)
        client = GitHubContents("token", "owner/repo", opener=opener)
        sha = client.write_json("incoming/gateway_state.json", {"x": 1}, expected_sha="oldsha")
        self.assertEqual(sha, "commit123")
        self.assertEqual(captured["body"]["sha"], "oldsha")
        self.assertEqual(captured["body"]["branch"], "book-inbox")

    def test_custom_commit_message_is_supported_for_task_triggers(self):
        captured = {}
        def opener(req, timeout=30):
            captured["body"] = json.loads(req.data)
            return Response({"commit": {"sha": "taskcommit"}}, 201)
        client = GitHubContents("token", "owner/repo", opener=opener)
        client.write_json(".gateway/tasks/" + "a" * 64 + ".json",
                          {"task_type": "textbook_pdf"}, expected_sha=None,
                          message="Gateway: register Feishu textbook PDF task")
        self.assertEqual(captured["body"]["message"], "Gateway: register Feishu textbook PDF task")
        self.assertNotIn("[skip ci]", captured["body"]["message"])

    def test_conflict_fails_closed(self):
        client = GitHubContents("token", "owner/repo", opener=lambda *a, **k: Response({}, 409))
        with self.assertRaises(ContentsAPIError):
            client.write_json("incoming/gateway_state.json", {"x": 1}, expected_sha="stale")


if __name__ == "__main__":
    unittest.main()
