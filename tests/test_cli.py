import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from pr_radar.cli import main

SAMPLE = [
    {"number": 1, "title": "Prevent MediaCard re-renders on watched toggle",
     "body": "Memoize MediaCard so a watched toggle re-renders one card.",
     "html_url": "https://example.test/pull/1", "user": {"login": "bot"}},
    {"number": 2, "title": "Optimize MediaCard rendering, prevent re-renders",
     "body": "Only the toggled MediaCard re-renders when watched changes.",
     "html_url": "https://example.test/pull/2", "user": {"login": "bot"}},
    {"number": 3, "title": "Add dark mode toggle", "body": "Theme switch in settings.",
     "html_url": "https://example.test/pull/3", "user": {"login": "human"}},
]


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prs.json"
            path.write_text(json.dumps(SAMPLE), encoding="utf-8")
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = main(["--input", str(path), "--threshold", "0.3", *args])
            return code, buffer.getvalue()

    def test_markdown_report(self):
        code, output = self.run_cli()
        self.assertEqual(code, 0)
        self.assertIn("Cluster 1", output)
        self.assertIn("Suggested keeper", output)

    def test_json_report_and_fail_flag(self):
        code, output = self.run_cli("--format", "json", "--fail-on-duplicates")
        self.assertEqual(code, 1)
        payload = json.loads(output)
        self.assertEqual(payload["pull_requests_scanned"], 3)
        self.assertEqual(len(payload["duplicate_clusters"]), 1)


if __name__ == "__main__":
    unittest.main()
