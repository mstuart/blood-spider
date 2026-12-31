"""Synthetic ISPRAS selection and replay checks. No saved articles needed."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen as s


def span(start, end, text, category="text"):
    return dict(globalOffsets=dict(start=start, end=end), hypertextlabels=[category], text=text)


def article(n, host="example.org", size=60):
    text = " ".join(f"слово{n}x{i}" for i in range(size))
    return dict(id=n, url=f"https://{host}/{n}", html=f"<main>{text}</main>", labels=[span(1, 2, text)])


class Selection(unittest.TestCase):
    def test_strict_pinned_json(self):
        def load(raw, pin=None):
            path = Mock()
            path.stat.return_value.st_size = len(raw)
            path.read_bytes.return_value = raw
            with patch.multiple(s, SIZE=len(raw), COUNT=1, PIN=pin or s.digest(raw)):
                return list(s.source(path))

        record = article(1)
        valid = json.dumps([record], ensure_ascii=False).encode()
        self.assertEqual(load(valid), [(s.digest("ispras/0"), record)])
        with self.assertRaisesRegex(ValueError, "digest"):
            load(b"malformed", s.digest(valid))
        for invalid in (b"[]", b"{}", b"[{}]", valid + b"[]", valid.replace(b'{', b'{"x":NaN,', 1),
                        valid.replace(b'{', b'{"x":1, "x":2,', 1), b"\xff"):
            with self.assertRaises(ValueError):
                load(invalid)

    def test_span_order_and_exact_duplicates(self):
        first = span(1, 2, " Один ", " TeXt ")
        second = span(2, 30, "Два")
        third = span(100, 200, "Два")
        ignored = span(1, 300, "Заголовок", "title")
        labels = [third, second, first, ignored, second.copy()]
        self.assertEqual(s.reference(labels), (" Один \nДва\nДва", None))
        self.assertEqual(s.reference([ignored]), ("", "missing body"))

    def test_invalid_spans_exclude_whole_reference(self):
        good = span(2, 4, "A")
        for bad in [span(1, 3, "B"), span(2, 4, "B"), span(0, 8, "A")]:
            self.assertEqual(s.reference([good, bad]), ("", "conflicting body spans"))
        for bad in [
            span(True, 2, "B"), span(-1, 0, "B"), span("4", 5, "B"), span(4, 4, "B"),
            span(5, 4, "B"), span(4, 5, "  "), span(4, 5, None), dict(good, globalOffsets=None),
            dict(good, hypertextlabels=["text", "title"]),
        ]:
            self.assertEqual(s.reference([good, bad]), ("", "invalid body span"))

    def test_quality(self):
        matches = s.news.Overlap()
        s.candidate(matches, "k", article(0, size=36))
        self.assertFalse(matches.excluded["k"])
        record = article(0)
        for invalid, reason in [
            (dict(record, labels=[]), "missing body"),
            (article(0, size=35), "short reference"),
            (dict(record, url=""), "missing site"),
            (dict(record, html=""), "invalid source"),
            (dict(record, html='<meta property="og:url" content="https://example.net">' + record["html"]),
             "missing or conflicting site"),
        ]:
            matches = s.news.Overlap()
            s.candidate(matches, "k", invalid)
            self.assertIn(reason, matches.excluded["k"])
        text = record["labels"][0]["text"]
        for tag in ("script", "style", "noscript", "template", "title"):
            matches = s.news.Overlap()
            s.candidate(matches, "k", dict(record, html=f"<{tag}>{text}</{tag}><p>other</p>"))
            self.assertIn("low source support", matches.excluded["k"])

    def test_internal_overlap_and_replay(self):
        records = [article(i) for i in range(6)]
        records[0]["html"] += records[1]["html"]
        records[2]["url"] = records[3]["url"] + "/?x"
        source = [(s.digest(str(i)), row) for i, row in enumerate(records)]
        keys = [key for key, record in source]
        with (patch.object(s, "source", return_value=source), patch.object(s, "COUNT", len(source)),
              patch.object(s.old, "checked_versions"), patch.object(s, "prior")):
            data = s.audit(SimpleNamespace(source=None))
            for key in keys[:2]:
                self.assertIn("internal phrases", data["excluded"][key])
            for key in keys[2:4]:
                self.assertIn("internal url", data["excluded"][key])
            self.assertEqual(list(data["retained"]), keys[4:])
            self.assertNotIn("example.org", json.dumps(data))
            self.assertEqual(data["order"], s.news.commitment(keys[4:]))
            self.assertEqual(data["retained"][keys[4]][6], len(records[4]["html"].encode()))
            replay = list(s.inputs(None, data))
            self.assertEqual(replay[0], (keys[4], records[4]["html"], s.tokens(records[4]["labels"][0]["text"])))
            records[4]["html"] += "changed"
            with self.assertRaisesRegex(ValueError, "content changed"):
                list(s.inputs(None, data))

    def test_empty_selection(self):
        source = [("k", dict(article(0), labels=[]))]
        with (patch.object(s, "source", return_value=source), patch.object(s, "COUNT", 1),
              patch.object(s.old, "checked_versions"), patch.object(s, "prior")):
            data = s.audit(SimpleNamespace(source=None))
            self.assertEqual(data["retained"], {})
            self.assertEqual(data["excluded"], {"k": ["missing body"]})
            self.assertEqual(list(s.inputs(None, data)), [])

    def test_prior_publishers(self):
        matches = s.news.Overlap()
        for i, host in enumerate(("example.org", "sub.example.org", "example.net", "example.com")):
            s.candidate(matches, str(i), article(i, host))
        other = article(0, "example.edu")
        # Include a publisher page with no usable HTML, and keep testing to the last candidate.
        earlier = [(None, other["url"], b"<p>other</p>", "")] * (s.publishers.COUNT - 2)
        earlier += [
            (None, article(2, "example.net")["url"], b"", other["labels"][0]["text"]),
            (None, other["url"], article(3)["html"].encode(), ""),
        ]
        args = SimpleNamespace(publishers=None)
        with (patch.object(s.publishers, "prior") as prior,
              patch.object(s.publishers, "source", return_value=earlier)):
            s.prior(matches, args)
            prior.assert_called_once_with(matches, args)
            matches.propagate()
            self.assertIn("prior reference", matches.excluded["0"])
            self.assertIn("prior overlap on same site", matches.excluded["1"])
            self.assertIn("prior url", matches.excluded["2"])
            self.assertIn("prior html", matches.excluded["3"])
            self.assertIn("prior phrases", matches.excluded["3"])
            earlier.pop()
            with self.assertRaisesRegex(ValueError, "incomplete prior"):
                s.prior(matches, args)


if __name__ == "__main__":
    unittest.main()
