"""Download overlap remains bounded, ordered and separate from SQLite checks."""
import threading
import unittest
from unittest.mock import MagicMock

from ingest.prefetch import prefetch_pages
from ingest.web import SourceRejected


class PrefetchTests(unittest.TestCase):
    def test_next_download_runs_while_caller_processes_current_page(self):
        next_started = threading.Event()
        finish = threading.Event()

        def fetch(url):
            if url == "second":
                next_started.set()
                if not finish.wait(2):
                    raise RuntimeError("Caller did not release download")
            return b"html"

        pages = prefetch_pages(MagicMock(get=fetch), ["first", "second"], window=1)
        try:
            self.assertEqual(next(pages), ("first", b"html", None))
            self.assertTrue(next_started.wait(2))
        finally:
            finish.set()
            pages.close()

    def test_order_failure_and_cache_checks_stay_on_caller_thread(self):
        caller = threading.get_ident()
        checked = []

        def skip(url):
            self.assertEqual(threading.get_ident(), caller)
            checked.append(url)
            return url == "cached"

        def fetch(url):
            self.assertNotEqual(threading.get_ident(), caller)
            if url == "bad":
                raise SourceRejected("failed")
            return url.encode()

        result = list(prefetch_pages(MagicMock(get=fetch), ["cached", "a", "bad", "b"],
                                     window=2, should_skip=skip))
        self.assertEqual([row[0] for row in result], ["a", "bad", "b"])
        self.assertIsInstance(result[1][2], SourceRejected)
        self.assertEqual(checked, ["cached", "a", "bad", "b"])

    def test_buffer_does_not_consume_entire_input_and_can_be_disabled(self):
        checked = []
        fetcher = MagicMock()
        fetcher.get.return_value = b"html"
        pages = prefetch_pages(fetcher, [str(n) for n in range(100)], window=2,
                               should_skip=lambda url: checked.append(url) or False)
        try:
            next(pages)
            self.assertEqual(len(checked), 3)
            self.assertLessEqual(fetcher.get.call_count, 3)
        finally:
            pages.close()

        caller = threading.get_ident()

        def fetch(url):
            self.assertEqual(threading.get_ident(), caller)
            return b"html"

        self.assertEqual(list(prefetch_pages(MagicMock(get=fetch), ["a"], window=0)),
                         [("a", b"html", None)])
