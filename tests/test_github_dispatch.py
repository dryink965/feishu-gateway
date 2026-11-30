import json
import unittest
from urllib.error import HTTPError

from scripts.github_dispatch import GitHubActions, GitHubDispatchError


class Response:
    status = 204
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self): return b""


class GitHubDispatchTests(unittest.TestCase):
    def test_dispatches_only_allowlisted_workflow_with_expected_payload(self):
        captured = {}
        def opener(request, timeout=30):
            captured["url"] = request.full_url
            captured["payload"] = json.loads(request.data)
            captured["authorization"] = request.get_header("Authorization")
            return Response()
        client = GitHubActions("secret-token", opener=opener)
        client.dispatch_textbook_workflow("translate-initial.yml", inputs={"book_id": "rudin"})
        self.assertTrue(captured["url"].endswith("/actions/workflows/translate-initial.yml/dispatches"))
        self.assertEqual(captured["payload"], {"ref": "main", "inputs": {"book_id": "rudin"}})
        self.assertEqual(captured["authorization"], "Bearer secret-token")

    def test_rejects_arbitrary_workflow_and_non_main_ref(self):
        client = GitHubActions("token", opener=lambda *a, **k: Response())
        with self.assertRaises(ValueError):
            client.dispatch_textbook_workflow("feishu-inbox.yml")
        with self.assertRaises(ValueError):
            client.dispatch_textbook_workflow("review-translation.yml", ref="book-inbox")

    def test_rejects_unknown_inputs_and_invalid_book_id(self):
        client = GitHubActions("token", opener=lambda *a, **k: Response())
        with self.assertRaises(ValueError):
            client.dispatch_textbook_workflow("build-pdf.yml", inputs={"book_id": "../secret"})
        with self.assertRaises(ValueError):
            client.dispatch_textbook_workflow("build-pdf.yml", inputs={"surprise": "true"})

    def test_validates_build_scope(self):
        client = GitHubActions("token", opener=lambda *a, **k: Response())
        with self.assertRaises(ValueError):
            client.dispatch_textbook_workflow("build-pdf.yml", inputs={"book_id": "rudin", "build_scope": "delete"})

    def test_handoff_requires_all_fields_and_sha256(self):
        client = GitHubActions("token", opener=lambda *a, **k: Response())
        with self.assertRaises(ValueError):
            client.dispatch_textbook_workflow("validate-chatgpt-translation.yml", inputs={"book_id": "rudin"})
        values = {key: "x" for key in (
            "book_id", "chapter_id", "translation_path", "content_sha256",
            "content_commit_sha", "source_commit_sha", "task_id", "idempotency_key",
        )}
        values["content_sha256"] = "x" * 64
        with self.assertRaises(ValueError):
            client.dispatch_textbook_workflow("validate-chatgpt-translation.yml", inputs=values)

    def test_non_204_response_is_not_success(self):
        def opener(*args, **kwargs):
            raise HTTPError("https://api.github.com", 403, "forbidden", {}, None)
        client = GitHubActions("token", opener=opener)
        with self.assertRaises(GitHubDispatchError):
            client.dispatch_textbook_workflow("review-translation.yml", inputs={"book_id": "rudin"})

    def test_token_is_required(self):
        with self.assertRaises(ValueError):
            GitHubActions("")


if __name__ == "__main__":
    unittest.main()
