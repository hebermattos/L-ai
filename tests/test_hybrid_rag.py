"""Hybrid retrieval, FTS migration and command-preserving chunk boundaries."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock

from ingest.chunking import MAX_CHUNK_SIZE, chunks
from ingest.cli import extract_markdown
from ingest.rag import RagIndex


class ChunkTests(unittest.TestCase):
    def test_sections_keep_context_without_mixing_neighbors(self):
        parts = chunks("# Guide\n\n## SYN\n\nUse -sS.\n\n## Connect\n\nUse -sT.")
        self.assertEqual(len(parts), 2)
        self.assertIn("# Guide\n## SYN", parts[0])
        self.assertIn("-sS", parts[0])
        self.assertNotIn("-sT", parts[0])
        self.assertIn("# Guide\n## Connect", parts[1])

    def test_code_block_remains_intact_next_to_long_paragraph(self):
        example = "```bash\nnmap -sS -p 80,443 localhost\nnmap -sT localhost\n```"
        parts = chunks("## Commands\n\n" + "Explanation. " * 70 + "\n\n" + example)
        self.assertTrue(any(example in part for part in parts))
        self.assertTrue(all(part.startswith("## Commands") for part in parts))

    def test_large_code_splits_on_lines_with_balanced_fences_and_size_bounds(self):
        commands = [f"nmap -p {number} localhost" for number in range(400)]
        parts = chunks("# Guide\n\n## Examples\n\nIntro.\n\n```bash\n" + "\n".join(commands) + "\n```")
        self.assertTrue(all(len(part) <= MAX_CHUNK_SIZE for part in parts))
        for command in commands:
            self.assertTrue(any(command in part.splitlines() for part in parts))
        for part in parts:
            if "```bash" in part:
                self.assertEqual(sum(line.startswith("```") for line in part.splitlines()), 2)
        self.assertTrue(all(len(part) <= MAX_CHUNK_SIZE for part in chunks("x" * 12000)))

    def test_longer_closing_fence_does_not_swallow_next_section(self):
        parts = chunks("## First\n\n   ```bash\nnmap -sS localhost\n   ````\n\n## Second\n\nOther text.")
        self.assertEqual(len(parts), 2)
        self.assertIn("## Second", parts[1])

    def test_html_headings_and_preformatted_examples_are_preserved(self):
        html = b'''<html><body><article><h1>Nmap guide</h1><h2>Commands</h2>
        <p>This explains local port scanning and gives two practical examples. Read the commands carefully before using the examples.</p>
        <pre>nmap -sS localhost\nnmap -sT localhost</pre></article></body></html>'''
        _, body = extract_markdown("https://example.org/guide", html)
        self.assertIn("## Commands", body)
        self.assertIn("```\nnmap -sS localhost\nnmap -sT localhost\n```", body)


class HybridTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "rag.sqlite3"
        self.index = RagIndex(self.path, "http://unused")
        self.addCleanup(self.index.close)
        self.index._embed = MagicMock(side_effect=lambda texts: [
            [0.0, 1.0] if "target document" in text else [1.0, 0.0] for text in texts
        ])

    def test_exact_command_overcomes_incorrect_semantic_neighbor(self):
        self.index.index_document("default", "decoy", "Network", "Unrelated network scanning guidance.")
        self.index.index_document("default", "syn", "SYN", "target document: Use -sS for a SYN scan.")
        other = self.index.create_collection("Other")["id"]
        self.index.index_document(other, "private", "-sS", "-sS belongs to another collection.")
        self.assertEqual(self.index.retrieve("default", "-sS", 1, mode="semantic")[0]["source"], "decoy")
        for mode in ["hybrid", "keyword"]:
            found = self.index.retrieve("default", "-sS", 1, mode=mode)
            self.assertEqual(found[0]["source"], "syn")
            self.assertEqual(found[0]["matched_identifiers"], ["-sS"])
            self.assertIn("passage_id", found[0])

    def test_keyword_search_preserves_flag_case_and_needs_no_ollama(self):
        self.index.index_document("default", "lower", "Output", "Use -o for output.")
        self.index.index_document("default", "upper", "OS", "Use -O to detect the operating system.")
        self.index._embed.reset_mock()
        self.assertEqual(self.index.retrieve("default", "-O", 1, mode="keyword")[0]["source"], "upper")
        self.index._embed.assert_not_called()
        self.assertEqual(self.index.retrieve("default", '" OR NOT * : NEAR() --unknown', mode="keyword"), [])

    def test_fts_tracks_updates_reindex_and_cascade_deletion(self):
        doc = self.index.index_document("default", "source", "Book", "Oldtoken content.")
        self.index.index_document("default", "source", "Book", "Newtoken content.")
        self.assertEqual(self.index.retrieve("default", "Oldtoken", mode="keyword"), [])
        self.assertEqual(len(self.index.retrieve("default", "Newtoken", mode="keyword")), 1)
        self.index.reindex_all()
        self.assertEqual(len(self.index.retrieve("default", "Newtoken", mode="keyword")), 1)
        self.index.delete_document(doc, "default")
        self.assertEqual(self.index.retrieve("default", "Newtoken", mode="keyword"), [])
        self.assertEqual(self.index.db.execute("SELECT count(*) FROM chunks_fts").fetchone()[0], 0)

    def test_existing_chunks_get_fts_without_regenerating_embeddings(self):
        self.index.index_document("default", "source", "Book", "Existingtoken content.")
        before = self.index.db.execute("SELECT embedding FROM chunks").fetchall()
        with self.index.db:
            for trigger in ["insert", "delete", "update", "title"]:
                self.index.db.execute(f"DROP TRIGGER chunks_fts_{trigger}")
            self.index.db.execute("DROP TABLE chunks_fts")
        self.index._embed.reset_mock()
        self.index._migrate_fts()
        self.index._migrate_fts()
        self.assertEqual(len(self.index.retrieve("default", "Existingtoken", mode="keyword")), 1)
        self.index._embed.assert_not_called()
        self.assertEqual(self.index.db.execute("SELECT embedding FROM chunks").fetchall(), before)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM chunks_fts").fetchone()[0], len(before))
