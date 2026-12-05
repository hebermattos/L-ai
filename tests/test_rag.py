"""Tests for local embedding storage, retrieval, and Ollama chat requests."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import requests

from ingest.rag import RagIndex


class RagIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "rag.sqlite3"
        self.index = RagIndex(self.path, "http://ollama:11434")
        self.addCleanup(self.index.close)

    @staticmethod
    def response(payload):
        result = MagicMock()
        result.raise_for_status.return_value = None
        result.json.return_value = payload
        return result

    def test_collection_scoped_retrieval_and_source_attribution(self):
        def fake_post(url, **kwargs):
            if url.endswith("/api/embed"):
                inputs = kwargs["json"]["input"]
                return self.response({
                    "embeddings": [
                        [1.0, 0.0] if "matching" in text.lower() or "needle" in text.lower()
                        else [0.0, 1.0]
                        for text in inputs
                    ]
                })
            return self.response({
                "message": {"content": "The answer is in the matching passage [Source 1]."}
            })

        self.index.session.post = MagicMock(side_effect=fake_post)
        default = self.index.resolve_collection()
        other = self.index.create_collection("Other")["id"]
        self.index.index_document(default, "local://book", "Book", "The matching passage contains the needle.")
        self.index.index_document(other, "local://other", "Other", "A different passage.")

        result = self.index.chat("lai", default, "needle")
        self.assertIn("[Source 1]", result["answer"])
        self.assertEqual(result["sources"][0]["source"], "local://book")
        self.assertEqual(
            self.index.retrieve(other, "needle")[0]["source"],
            "local://other",
        )

    def test_failed_reembedding_keeps_previous_document(self):
        post = MagicMock()
        self.index.session.post = post
        post.return_value = self.response({"embeddings": [[0.5, 0.5]]})
        collection = self.index.resolve_collection()
        doc_id = self.index.index_document(collection, "source", "Original", "Original content.")
        post.side_effect = requests.ConnectionError("offline")
        with self.assertRaisesRegex(RuntimeError, "Ollama embedding request failed"):
            self.index.index_document(collection, "source", "Changed", "Changed content.")
        self.assertEqual(self.index.document(doc_id)["body"], "Original content.")

    def test_collection_names_must_be_unique(self):
        self.index.create_collection("Projects")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.index.create_collection("Projects")

    def test_embedding_model_change_requires_and_supports_reindex(self):
        post = MagicMock()
        self.index.session.post = post
        post.return_value = self.response({"embeddings": [[1.0, 0.0]]})
        collection = self.index.resolve_collection()
        self.index.index_document(collection, "source", "Book", "Document content.")
        self.index.close()

        updated = RagIndex(self.path, "http://ollama:11434", "other-embed-model")
        self.addCleanup(updated.close)
        updated.session.post = post
        with self.assertRaisesRegex(RuntimeError, "reindex"):
            updated.retrieve(collection, "question")
        self.assertEqual(updated.reindex_all(), 1)
        self.assertEqual(updated.retrieve(collection, "question")[0]["title"], "Book")

    def test_ollama_session_ignores_environment_proxies(self):
        self.assertFalse(self.index.session.trust_env)


if __name__ == "__main__":
    unittest.main()
