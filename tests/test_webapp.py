"""HTTP interface tests using mocked local Ollama endpoints."""
from io import BytesIO
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from ingest.rag import RagIndex
from ingest.webapp import create_app


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.index = RagIndex(Path(self.temp.name) / "rag.sqlite3", "http://ollama:11434")
        self.addCleanup(self.index.close)
        self.app = create_app(self.index)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    @staticmethod
    def mock_response(payload):
        response = MagicMock()
        response.raise_for_status.return_value = None
        response.json.return_value = payload
        return response

    def test_upload_and_chat_show_indexed_sources(self):
        def fake_post(url, **kwargs):
            if url.endswith("/api/embed"):
                return self.mock_response({
                    "embeddings": [[0.1, 0.9] for _ in kwargs["json"]["input"]]
                })
            return self.mock_response({"message": {"content": "Answer [Source 1]."}})

        self.index.session.post = MagicMock(side_effect=fake_post)
        response = self.client.post(
            "/api/documents",
            data={
                "collection_id": "default",
                "file": (BytesIO(b"Some useful local text with enough content to search."), "notes.txt"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 201, response.json)
        self.assertEqual(response.json["title"], "notes")

        response = self.client.post(
            "/api/chat",
            json={"collection_id": "default", "question": "What does the note say?"},
        )
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["answer"], "Answer [Source 1].")
        self.assertEqual(response.json["sources"][0]["title"], "notes")
        passage = response.json["sources"][0]
        self.assertEqual(passage["label"], "Source 1")
        self.assertIn("Some useful local text", passage["content"])
        self.assertEqual(passage["retrieval_method"], "hybrid")
        chat_request = self.index.session.post.call_args.kwargs["json"]
        self.assertIn(passage["content"], chat_request["messages"][0]["content"])

    def test_rejects_unsupported_upload_type(self):
        response = self.client.post(
            "/api/documents",
            data={
                "collection_id": "default",
                "file": (BytesIO(b"not supported"), "script.py"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Supported formats", response.json["error"])

    def test_unknown_collection_is_reported(self):
        response = self.client.get("/api/documents?collection_id=missing")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Unknown knowledge collection", response.json["error"])

    @patch("ingest.webapp.create_app")
    @patch.dict("os.environ", {}, clear=True)
    def test_native_server_defaults_to_loopback(self, create_app):
        from ingest.webapp import main

        main()
        create_app.return_value.run.assert_called_once_with(host="127.0.0.1", port=3000)

    @patch("ingest.webapp.create_app")
    @patch.dict("os.environ", {"L_AI_HOST": "0.0.0.0"})
    def test_container_can_bind_to_all_interfaces(self, create_app):
        from ingest.webapp import main

        main()
        create_app.return_value.run.assert_called_once_with(host="0.0.0.0", port=3000)


if __name__ == "__main__":
    unittest.main()
