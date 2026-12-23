"""Keeps the repository cheap to read: the index is complete and no source file is large."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Index(unittest.TestCase):
    def test_index_and_sizes(self):
        index = (ROOT / "AGENTS.md").read_text("utf-8")
        self.assertLess(len(index), 4900)
        for folder in ("server", "server/web", "computer"):
            for f in (ROOT / folder).iterdir():
                if f.suffix in (".py", ".js", ".css", ".html", ".sh"):
                    self.assertIn(f"`{f.name}`", index)
                    self.assertLess(f.stat().st_size, 16_000, f.name)

    def test_page_has_no_repeated_id(self):
        ids = [i for f in (ROOT / "server" / "web").glob("*.html") for i in re.findall(r' id="(\w+)"', f.read_text("utf-8"))]
        self.assertEqual([i for i in ids if ids.count(i) > 1], [])


if __name__ == "__main__":
    unittest.main()
