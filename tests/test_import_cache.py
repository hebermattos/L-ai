"""Persistent URL cache avoids network requests and force rebuilds embeddings."""
from contextlib import redirect_stdout
import hashlib
import io
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ingest.cli import run
from ingest.state import IngestState


URL = "https://example.org/page"


class ImportCacheTests(unittest.TestCase):
    def test_cache_survives_restart_force_refreshes_and_missing_document_retries(self):
        with TemporaryDirectory() as temp:
            index_path = Path(temp) / "rag.sqlite3"
            state_path = Path(temp) / "state.sqlite3"
            args = ["--url", URL + "#section", "--allow-domain", "example.org",
                    "--index", str(index_path), "--state", str(state_path)]
            with patch("ingest.cli.SafeFetcher") as fetcher, patch(
                "ingest.cli.extract_markdown", return_value=("Title", "body " * 40)
            ), patch("ingest.rag.RagIndex._embed", side_effect=lambda texts: [[1.0, 0.0] for _ in texts]) as embed:
                fetcher.return_value.get.return_value = b"html"
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(run(args), 0)
                    first_embeddings = embed.call_count
                    self.assertGreater(first_embeddings, 0)
                    self.assertEqual(run(args), 0)
                    self.assertEqual(fetcher.return_value.get.call_count, 1)
                    self.assertEqual(embed.call_count, first_embeddings)
                    self.assertEqual(run([*args, "--force"]), 0)
                    self.assertEqual(fetcher.return_value.get.call_count, 2)
                    self.assertGreater(embed.call_count, first_embeddings)
                    with sqlite3.connect(index_path) as db:
                        self.assertEqual(db.execute("SELECT count(*) FROM documents").fetchone()[0], 1)
                        db.execute("DELETE FROM documents")
                    self.assertEqual(run(args), 0)
                    self.assertEqual(fetcher.return_value.get.call_count, 3)
                self.assertIn("SKIPPED " + URL, output.getvalue())
            with IngestState(state_path) as state:
                self.assertEqual(state.db.execute("SELECT url_hash FROM pages").fetchone()[0],
                                 hashlib.sha256(URL.encode()).hexdigest())

    def test_failed_fetch_is_retried_and_dry_run_does_not_use_cache(self):
        from ingest.web import SourceRejected

        with TemporaryDirectory() as temp:
            args = ["--url", URL, "--allow-domain", "example.org", "--index",
                    str(Path(temp) / "rag.sqlite3"), "--state", str(Path(temp) / "state.sqlite3")]
            with patch("ingest.cli.SafeFetcher") as fetcher, patch(
                "ingest.cli.extract_markdown", return_value=("Title", "body " * 40)
            ), patch("ingest.rag.RagIndex._embed", side_effect=lambda texts: [[1.0] for _ in texts]), redirect_stdout(io.StringIO()):
                fetcher.return_value.get.side_effect = [SourceRejected("unavailable"), b"html", b"html"]
                self.assertEqual(run(args), 1)
                self.assertEqual(run(args), 0)
                self.assertEqual(run([*args, "--dry-run"]), 0)
                self.assertEqual(fetcher.return_value.get.call_count, 3)

    def test_existing_state_migrates_hashes_and_isolates_collections(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "state.sqlite3"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE pages(url TEXT,knowledge_id TEXT,hash TEXT,file_id TEXT,status TEXT,PRIMARY KEY(url,knowledge_id))")
                db.execute("INSERT INTO pages VALUES (?,?,?,?,?)", (URL, "a", "content", "file", "ready"))
            with IngestState(path) as state:
                self.assertEqual(state.get(URL, "a")["file_id"], "file")
                self.assertIsNone(state.get(URL, "b"))
                state.migrate()
                self.assertEqual(state.db.execute("SELECT url_hash FROM pages").fetchone()[0],
                                 hashlib.sha256(URL.encode()).hexdigest())

    def test_crawler_skips_known_pages_before_fetch(self):
        from ingest.crawler import crawl
        from unittest.mock import MagicMock

        fetcher = MagicMock()
        fetcher.domains = {"example.org"}
        fetcher.get.return_value = b'<a href="/old">Old</a><a href="/new">New</a>'
        skipped = []

        def should_skip(url):
            if url.endswith("/old"):
                skipped.append(url)
                return True
            return False

        pages = list(crawl(fetcher, [URL], max_depth=1, should_skip=should_skip))
        self.assertEqual([page[0] for page in pages], [URL, "https://example.org/new"])
        self.assertEqual(skipped, ["https://example.org/old"])
        self.assertEqual(fetcher.get.call_count, 2)
