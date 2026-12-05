"""Run source-rendering DOM unit tests when Node is installed."""
from pathlib import Path
import shutil
import subprocess
import unittest


class SourceRenderingTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is unavailable for DOM unit tests")
    def test_source_rendering(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([shutil.which("node"), "--test", str(root / "tests/test_sources_ui.cjs")],
                                cwd=root, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
