"""Validate curated sources and batching without network or actual imports."""
from contextlib import redirect_stdout
import io
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ingest.cli import parse_args, prepare_inputs
from ingest.manifests import read_url_lines
from ingest.web import normalized_url


ROOT = Path(__file__).resolve().parents[1]


class NmapSourcesTests(unittest.TestCase):
    def test_manifest_is_unique_and_every_batch_respects_cli_limits(self):
        urls = read_url_lines(ROOT / "sources/nmap/official-urls.txt")
        normalized = [normalized_url(url, {"nmap.org"}) for url in urls]
        self.assertEqual(len(normalized), len(set(normalized)))
        for start in range(0, len(urls), 100):
            args = ["--allow-domain", "nmap.org", "--max-urls", "100"]
            for url in urls[start:start + 100]:
                args.extend(["--url", url])
            self.assertEqual(len(prepare_inputs(parse_args(args)).urls), len(urls[start:start + 100]))

    def test_batch_launcher_preserves_flags_and_reports_partial_failures(self):
        script = (ROOT / "scripts/import-nmap.sh").read_text()
        launcher = script.rsplit("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
        flags = ["--allow-domain", "nmap.org", "--knowledge-name", "Nmap",
                 "--dry-run", "--force", "--prefetch", "2"]
        urls = read_url_lines(ROOT / "sources/nmap/official-urls.txt")
        batch_count = (len(urls) + 99) // 100
        results = [SimpleNamespace(returncode=1)] + [SimpleNamespace(returncode=0)] * (batch_count - 1)
        with patch("sys.argv", ["-", *flags]), patch("subprocess.run", side_effect=results) as run, redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:
                exec(compile(launcher, "import-nmap launcher", "exec"), {})
        self.assertEqual(stopped.exception.code, 1)
        self.assertEqual(run.call_count, batch_count)
        imported = []
        for call in run.call_args_list:
            command = call.args[0]
            self.assertEqual(command[3:3 + len(flags)], flags)
            batch_urls = [command[i+1] for i, arg in enumerate(command) if arg == "--url"]
            self.assertLessEqual(len(batch_urls), 100)
            imported.extend(batch_urls)
        self.assertEqual(imported, urls)
