"""Local knowledge collection CLI behavior."""
import json
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO

from ingest.knowledge import run


class KnowledgeCollectionCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.index = Path(self.temp.name) / "rag.sqlite3"

    def call_cli(self, *args):
        output = StringIO()
        errors = StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = run(["--index", str(self.index), *args])
        return code, output.getvalue(), errors.getvalue()

    def test_create_and_list_collections(self):
        code, output, error = self.call_cli("create", "--name", "Programming")
        self.assertEqual((code, error), (0, ""))
        created = json.loads(output)
        self.assertEqual(created["name"], "Programming")
        code, output, error = self.call_cli("list")
        self.assertEqual((code, error), (0, ""))
        self.assertEqual({item["name"] for item in json.loads(output)}, {"Default", "Programming"})

    def test_duplicate_collection_name_is_reported(self):
        self.call_cli("create", "--name", "Programming")
        code, output, error = self.call_cli("create", "--name", "Programming")
        self.assertEqual(code, 2)
        self.assertEqual(output, "")
        self.assertIn("A collection with that name already exists", error)
