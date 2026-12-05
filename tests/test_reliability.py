"""Unit tests for local import state and resumable RAG indexing."""
import hashlib
import pathlib
import sqlite3
import tempfile
import unittest

from ingest.service import ingest_page
from ingest.state import IngestState

URL = "https://example.org/book"
BODY = "A passage about hermeticism. " * 8
DOC = "# Book\n\n" + BODY


class StateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = pathlib.Path(self.tmp.name) / "ingest.sqlite3"

    def test_migrate_legacy_schema_and_isolate_collections(self):
        db = sqlite3.connect(self.path)
        db.execute(
            "CREATE TABLE pages(url TEXT PRIMARY KEY,hash TEXT NOT NULL,file_id TEXT NOT NULL,knowledge_id TEXT NOT NULL)"
        )
        db.execute("INSERT INTO pages VALUES (?,?,?,?)", (URL, "h", "id-a", "kb-a"))
        db.commit()
        db.close()
        state = IngestState(self.path)
        self.addCleanup(state.close)
        self.assertEqual(state.get(URL, "kb-a")["status"], "ready")
        state.save(URL, "kb-b", "h", "id-b", "ready")
        self.assertEqual(state.get(URL, "kb-a")["file_id"], "id-a")
        self.assertEqual(state.get(URL, "kb-b")["file_id"], "id-b")
        state.migrate()

    def test_duplicate_scoped_to_collection(self):
        state = IngestState(self.path)
        self.addCleanup(state.close)
        state.save(URL, "kb-a", "h", "f", "ready")
        self.assertTrue(state.duplicate("h", "kb-a", except_url="different"))
        self.assertFalse(state.duplicate("h", "kb-b", except_url="different"))


class FakeRag:
    def __init__(self, collection_id="kb-a"):
        self.collection_id = collection_id
        self.documents = {}
        self.fail_update = False

    def has_document(self, file_id):
        return file_id in self.documents

    def upload(self, name, markdown, source):
        document_id = hashlib.sha256(f"{self.collection_id}\0{source}".encode()).hexdigest()
        self.documents[document_id] = (name, markdown, source)
        return document_id

    def update_content(self, file_id, markdown):
        if self.fail_update:
            raise RuntimeError("embedding failed")
        name, _, source = self.documents[file_id]
        self.documents[file_id] = (name, markdown, source)


class IngestWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = IngestState(pathlib.Path(self.tmp.name) / "state.sqlite3")
        self.addCleanup(self.state.close)
        self.rag = FakeRag()

    def ingest(self, body=BODY, doc=DOC):
        return ingest_page(self.state, self.rag, URL, "Book", body, doc)

    def test_idempotence_and_collection_isolation(self):
        self.assertEqual(self.ingest(), "IMPORTED")
        self.assertEqual(self.ingest(), "UNCHANGED")
        self.rag.collection_id = "kb-b"
        self.assertEqual(self.ingest(), "IMPORTED")

    def test_retry_update_after_embedding_error(self):
        self.ingest()
        self.rag.fail_update = True
        with self.assertRaisesRegex(RuntimeError, "embedding failed"):
            self.ingest("new content", "# Changed")
        self.assertEqual(self.state.get(URL, "kb-a")["status"], "updating")
        self.rag.fail_update = False
        self.assertEqual(self.ingest("new content", "# Changed"), "UPDATED")
        self.assertEqual(self.state.get(URL, "kb-a")["status"], "ready")

    def test_missing_indexed_document_is_reimported(self):
        self.ingest()
        self.rag.documents.clear()
        self.assertEqual(self.ingest(), "IMPORTED")
        self.assertTrue(self.rag.documents)
