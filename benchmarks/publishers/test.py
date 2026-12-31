"""Synthetic selection and replay checks. No saved article text is needed."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen as s


def article(n):
    return " ".join(f"token{n}x{i}" for i in range(60))


def page(text):
    return f"<html><body><main><p>{text}</p></main></body></html>".encode()


class Selection(unittest.TestCase):
    def test_file_membership(self):
        def record(x):
            return dict(html_file=x * 32, link="https://example.org", text=article(x))

        files = {"html/" + k * 32 + ".html": k.encode() for k in "ab"}
        self.assertEqual([x[2] for x in s.pair(files, [record("b"), record("a")])], [b"b", b"a"])
        for invalid in ([record("a")], [record("a"), record("a")], [record("a"), record("c")]):
            with self.assertRaises(ValueError):
                list(s.pair(files, invalid))
        self.assertEqual(s.fingerprint(files), s.fingerprint(dict(reversed(list(files.items())))))
        self.assertNotEqual(s.fingerprint(files), s.fingerprint({**files, "extra": b""}))

    def test_inputs(self):
        url, raw, text = "https://example.org/a", page(article(1)), article(1)
        matches = s.news.Overlap()
        row, _ = s.inspect(matches, "k", url, raw, text)
        self.assertFalse(matches.excluded["k"])
        manifest = {"retained": {"k": row}, "excluded": {"x": ["short"]}}
        with patch.object(s, "source", return_value=[("x", url, b"", ""), ("k", url, raw, text)]):
            self.assertEqual(list(s.inputs(None, manifest)), [("k", raw.decode(), s.tokens(text))])
            row[2] = s.digest(b"changed")
            with self.assertRaises(ValueError):
                list(s.inputs(None, manifest))

    def test_page_quality(self):
        text = article(3)
        url = "https://example.org/b"
        for address, html, label, reason in [
            ("", page(text), text, "missing site"),
            (url, b"\xff", text, "invalid source"),
            (url, b"", text, "invalid source"),
            (url, page(text), "short", "short reference"),
            (url, page("other"), text, "low source support"),
            (url, page("<script>" + text + "</script>"), text, "low source support"),
            (url, b'<link rel="canonical" href="https://example.net">' + page(text),
             text, "missing or conflicting site"),
        ]:
            matches = s.news.Overlap()
            s.inspect(matches, "k", address, html, label)
            self.assertIn(reason, matches.excluded["k"])

    def test_internal_and_previous(self):
        matches = s.news.Overlap()
        bodies = {}
        for k, host in enumerate(["example.com", "example.net", "example.org", "sub.example.org"]):
            text = article(k)
            raw = page(text + (" " + article(0) if k == 1 else ""))
            _, body = s.inspect(matches, k, "https://" + host + "/" + str(k), raw, text)
            bodies[k] = s.tokens(text), body
        s.internal_matches(matches, bodies)
        self.assertIn("internal phrases", matches.excluded[0])
        self.assertIn("internal phrases", matches.excluded[1])
        self.assertFalse(matches.excluded[2])
        self.assertFalse(matches.excluded[3])
        matches.overlap(s.tokens(article(2)))
        matches.propagate()
        self.assertIn("prior reference", matches.excluded[2])
        self.assertIn("prior overlap on same site", matches.excluded[3])

    def test_repeated_urls(self):
        matches = s.news.Overlap()
        for k in (1, 2):
            s.inspect(matches, k, "https://example.org/repeat", page(article(k)), article(k))
        s.internal_matches(matches, {})
        for k in (1, 2):
            self.assertIn("internal url", matches.excluded[k])


if __name__ == "__main__":
    unittest.main()
