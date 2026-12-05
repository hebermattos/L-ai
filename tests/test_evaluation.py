"""Reference-source metrics and answer heuristics use no model or web service."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from ingest.evaluate import _contains_term, evaluate_index, load_cases, run
from ingest.manifests import read_url_lines


ROOT = Path(__file__).resolve().parents[1]


class EvaluationTests(unittest.TestCase):
    def test_nmap_reference_cases_use_existing_manifest_sources(self):
        cases = load_cases(ROOT / "eval/nmap.json")
        self.assertEqual(len(cases), 20)
        sources = set(read_url_lines(ROOT / "sources/nmap/official-urls.txt"))
        self.assertTrue(all(set(case["expected_sources"]) <= sources for case in cases))

    def test_metrics_measure_source_rank_and_missing_coverage(self):
        index = MagicMock()
        index.list_documents.return_value = [{"source": "expected"}]
        index.retrieve.side_effect = [[{"source": "other"}, {"source": "expected"}], []]
        cases = [{"id": "hit", "question": "q1", "expected_sources": ["expected"]},
                 {"id": "miss", "question": "q2", "expected_sources": ["missing"]}]
        report = evaluate_index(index, "collection", cases)
        self.assertEqual(report["hit_at_k"], 0.5)
        self.assertEqual(report["mean_source_recall_at_k"], 0.5)
        self.assertEqual(report["mrr_at_k"], 0.25)
        self.assertEqual(report["missing_sources"], ["missing"])
        index.chat.assert_not_called()

    def test_answer_checks_detect_invalid_citations_and_case_sensitive_flags(self):
        index = MagicMock()
        index.list_documents.return_value = [{"source": "expected"}]
        index.chat.return_value = {"sources": [{"source": "expected"}],
                                   "answer": "Use -o [Source 1] [Source 99]."}
        report = evaluate_index(index, "collection", [{"id": "flags", "question": "q",
                          "expected_sources": ["expected"], "answer_terms": [["-O"]]}], answer_model="lai")
        row = report["results"][0]
        self.assertEqual(row["answer_term_coverage"], 0)
        self.assertFalse(row["has_valid_citations"])
        self.assertTrue(row["expected_source_cited"])
        self.assertFalse(_contains_term("--script-args", "--script"))

    def test_invalid_dataset_and_missing_index_do_not_call_ollama(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "invalid.json"
            path.write_text('[{"id":"invalid"}]')
            with self.assertRaises(ValueError):
                load_cases(path)
            with patch("ingest.evaluate.RagIndex") as index:
                self.assertEqual(run(["--cases", str(ROOT / "eval/nmap.json"),
                                      "--index", str(Path(temp) / "missing.sqlite3")]), 2)
                index.assert_not_called()
