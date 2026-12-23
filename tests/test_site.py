"""The public page (docs/index.html): every text exists in the three languages, and every local file it uses is there."""
import re
import unittest
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"


class Site(unittest.TestCase):
    def setUp(self):
        self.html = (DOCS / "index.html").read_text("utf-8")

    def test_every_text_is_translated(self):
        keys = set(re.findall(r'data-(?:t|alt)="(\w+)"', self.html)) | {"title"}
        texts = (DOCS / "site" / "text.js").read_text("utf-8")
        portuguese, spanish = texts.split("\nes: {")
        for name, block in (("pt", portuguese), ("es", spanish.split("\n}};")[0])):
            found = set(re.findall(r'\b(\w+): "', block))
            self.assertEqual(found, keys, name)

    def test_local_files_exist(self):
        for path in re.findall(r'(?:src|href)="((?!https?:|#)[^"]+)"', self.html):
            self.assertTrue((DOCS / path.split("?")[0]).is_file(), path)


if __name__ == "__main__":
    unittest.main()
