"""Synthetic tests only. No research archive, labels, or reader outputs."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legacy_news import screen as s


def text(name, size=60):
    return " ".join(f"{name}{i}" for i in range(size))


def page(name, *, site="example.org", url=None, raw=None, html=None, label=None):
    if label is None:
        label = text(name)
    if html is None:
        html = f"<main>{label}</main>"
    if raw is None:
        raw = html.encode()
    return s.digest(name), url or f"https://{site}/{name}", raw, html, label


class Selection(unittest.TestCase):
    def screen(self, *items, previous=None):
        with patch.object(s, "prior", side_effect=previous):
            return s.filter_pages(iter(items), None)

    def test_quality(self):
        accepted = page("valid", label=text("valid", 40))
        eighty = page("limit", label=text("limit", 40), html=text("limit", 32))
        rejected = [
            (page("short", label=text("short", 39)), "short reference"),
            (page("insufficient", label=text("insufficient", 40), html=text("insufficient", 31)),
             "low source support"),
            (page("shuffled", html=" ".join(reversed(text("shuffled").split()))), "low source support"),
            (page("hidden", html="<script>" + text("hidden") + "</script>"), "low source support"),
            (page("missing", url="file:///story"), "missing site"),
            (page("empty", html=""), "invalid source"),
            (page("mixed", html='<meta property="og:url" content="https://elsewhere.com/">'
                  + text("mixed")), "missing or conflicting site"),
        ]
        data, keys = self.screen(accepted, eighty, *(item for item, _ in rejected))
        self.assertEqual(keys, [accepted[0], eighty[0]])
        for item, reason in rejected:
            self.assertIn(reason, data["excluded"][item[0]])

    def test_size_uses_decoded_utf8(self):
        item = page("café", raw=b"encoded")
        size = len(item[3].encode())
        with patch.object(s, "LIMIT", size):
            self.assertEqual(self.screen(item)[1], [item[0]])
        with patch.object(s, "LIMIT", size - 1):
            self.assertIn("oversized source", self.screen(item)[0]["excluded"][item[0]])

    def test_duplicates_exclude_both_even_when_one_is_already_disqualified(self):
        first = page("first", url="https://www.example.org/HELLO%20world/?x=1")
        for other, reason in [
            (page("other", url="http://example.org/hello%20WORLD#fragment", html=""), "url"),
            (page("other", raw=first[2]), "html"),
            (page("other", raw=b"other", html=first[3]), "html"),
            (page("other", label=first[4].upper()), "reference"),
            (page("other", html=text("other") + " " + text("first", 36)), "phrases"),
        ]:
            data, keys = self.screen(first, other)
            self.assertFalse(keys)
            for candidate in first, other:
                self.assertIn("internal " + reason, data["excluded"][candidate[0]])
        self.assertEqual(len(self.screen(first, page("other", html=text("other") + " " + text("first", 35)))[1]), 2)

    def test_prior_match_propagates_to_subdomains(self):
        def previous(matches, args):
            matches.previous({"example.com"}, b"earlier", "", s.tokens("prefix " + text("story", 36)))

        a, b = page("story"), page("sibling", site="news.example.org")
        c, d = page("direct", site="example.com"), page("other", site="other.net")
        data, keys = self.screen(a, b, c, d, previous=previous)
        self.assertEqual(keys, [d[0]])
        self.assertEqual(data["summary"]["reasons"],
                         {"prior phrases": 1, "prior overlap on same site": 1, "prior site": 1})

    def test_private_manifest_and_replay(self):
        a, b, bad = page("a"), page("b"), page("bad", label="short")
        data, keys = self.screen(a, bad, b)
        path = Mock()
        path.read_bytes.return_value = json.dumps(data).encode()
        self.assertEqual(s.load(path), data)
        self.assertEqual(keys, [a[0], b[0]])
        self.assertEqual(list(s.inputs([a, bad, b], data)),
                         [(k, h, s.tokens(t)) for k, _, _, h, t in (a, b)])
        for value in (a[0], b[0], bad[0], s.digest("example.org"), *data["retained"][a[0]][:5]):
            self.assertNotIn(value, json.dumps(data["summary"]))
        for value in (a[1], a[3], a[4], "example.org"):
            self.assertNotIn(value, json.dumps(data))
        self.assertEqual(sum(data["summary"]["prior"].values()), 15_076)
        for changed in ([a, a], [b, bad, a], [a, b], [a, bad, page("b", raw=b"changed")],
                        [a, bad, page("b", html="changed")], [a, bad, page("b", label="changed")],
                        [a, bad, page("b", site="example.net")]):
            with self.assertRaises(ValueError):
                list(s.inputs(changed, data))
        with self.assertRaises(ValueError):
            self.screen(a, a)
        with self.assertRaises(ValueError):
            self.screen(("plain name", *a[1:]))
        data["retained"][a[0]][5] += 1
        path.read_bytes.return_value = json.dumps(data).encode()
        with self.assertRaises(ValueError):
            s.load(path)


class History(unittest.TestCase):
    def test_technical_sources_and_deployments(self):
        sources = [dict(domain=d) for d in ("docs.example.org", "news.example.net", "example.com")]
        manifest = dict(paths={}, retained={}, excluded={})
        trees = [dict(source={}) for _ in sources]
        records = []
        for n in range(46):
            i = n % 3
            key, path = s.digest(str(n)), str(n)
            trees[i]["source"][path] = n
            manifest["paths"][key] = [i, path, "story"]
            url = "https://" + sources[i]["domain"] + "/story"
            if n < 13:
                raw, label, reason = b"<main>body</main>", "projected", ""
                site = s.digest(s.audit.site(sources[i]["domain"]))
                manifest["retained"][key] = s.pub.commitment(site, raw, label, s.tokens(label))
            else:
                raw, label, reason = b"", "", "unsupported HTML"
                manifest["excluded"][key] = [reason]
            records.append((key, manifest["paths"][key], url, raw, label, reason))
        raw_sources = [text("src" + str(n) + "x").encode() for n in range(46)]
        matches = s.news.Overlap()
        for host in ("example.org", "example.net", "example.com"):
            matches.add(host, host, host, b"candidate", [])
        matches.add("last", "unrelated.org", "last", b"x", s.tokens(raw_sources[-1].decode()))
        matches.add("body", "other.org", "body", b"y", ["body"])
        matches.add("label", "label.org", "label", b"z", ["projected"])
        with (
            patch.object(s.overlap, "prior", return_value=s.overlap.PRIOR) as previous,
            patch.object(s.compare, "select", return_value=(manifest, [])),
            patch.object(s.technical, "metadata", side_effect={"trees.json": trees, "sources.json": sources}.__getitem__),
            patch.object(s.technical, "blob", side_effect=lambda folder, n: raw_sources[n]) as blob,
            patch.object(s.technical, "candidates", return_value=records),
        ):
            args = SimpleNamespace(blobs=None)
            s.prior(matches, args)
            previous.assert_called_once_with(matches, args)
            self.assertEqual(blob.call_count, 46)
            for name in ("example.org", "example.net", "example.com"):
                self.assertIn("prior site", matches.excluded[name])
            for name in ("last", "body", "label"):
                self.assertIn("prior reference", matches.excluded[name])
            records.pop()
            with self.assertRaisesRegex(ValueError, "incomplete prior"):
                s.prior(matches, args)


if __name__ == "__main__":
    unittest.main()
