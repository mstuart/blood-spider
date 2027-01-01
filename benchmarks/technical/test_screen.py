"""Check offline pairing and input commitments with generated examples."""

import sys
import unittest
from hashlib import sha1
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from technical import screen as s


class Screen(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def add(self, raw):
        key = sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        (self.root / key).write_bytes(raw)
        return [key, len(raw)]

    def test_routes(self):
        path = "blog/2026-01-02-day/index.md"
        self.assertEqual(s.pair(0, path, "one"), "blog/one.html")
        for slug in ("", "one/two", "..", "one%2ftwo", "one#two"):
            self.assertIsNone(s.pair(0, path, slug))
        self.assertEqual(s.pair(1, "src/content/notes/day.mdx", ""), "notes/day/index.html")
        self.assertEqual(s.pair(2, "content/contributing/licensing.md", ""), "contributing/licensing/index.html")
        for i, path in enumerate(("blog/test/index.md", "src/content/notes/x/y.mdx", "content/contributing/index.md")):
            with self.assertRaises(ValueError):
                s.pair(i, path, "safe")

    def test_check_size_and_git_identity(self):
        identity = self.add(b"one")
        self.assertEqual(s.blob(self.root, identity), b"one")
        for raw in (b"two", b"three"):
            (self.root / identity[0]).write_bytes(raw)
            with self.assertRaises(ValueError):
                s.blob(self.root, identity)
        for invalid in (["../other", 1], ["a" * 40, s.LIMIT + 1]):
            with self.assertRaises(ValueError):
                s.blob(self.root, invalid)

    def test_reject_duplicate_even_if_other_source_is_dynamic(self):
        head = b"---\nslug: one\n---\n"
        first = "blog/2000-01-01-first/index.md"
        second = "blog/2000-01-02-second/index.md"
        tree = {"source": {first: self.add(head + b"Body"), second: self.add(head + b"import X")},
                "deploy": {"blog/one.html": self.add(b"<p>Body</p>")}}
        meta = {"sources.json": [dict(repo="example", source="source", domain="example.org")],
                "trees.json": [tree]}
        with patch.object(s, "metadata", side_effect=meta.__getitem__):
            a, b = list(s.candidates(self.root))
            self.assertEqual((a[-1], b[-1]), ("duplicate pairing", "MDX import or export"))
            del tree["source"][second]
            (key, paths, url, raw, text, reason), = s.candidates(self.root)
            self.assertEqual((url, reason), ("https://example.org/blog/one", ""))
            row = s.pub.commitment(s.digest("example.org"), raw, text, s.tokens(text))
            manifest = dict(paths={key: paths}, retained={key: row})
            self.assertEqual(list(s.inputs(self.root, manifest)), [(key, row[0], raw, text)])
            row[3] = s.digest("different")
            with self.assertRaises(ValueError):
                list(s.inputs(self.root, manifest))


if __name__ == "__main__":
    unittest.main()
