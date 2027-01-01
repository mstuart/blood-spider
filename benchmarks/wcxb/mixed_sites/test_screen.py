"""Synthetic selection checks. Never open the benchmark collections."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from wcxb.mixed_sites import screen as s


def page(key, site="example.org", count=36, path=None):
    text = " ".join(f"word{key}n{i}" for i in range(count))
    url = f"https://{site}/{path or key}"
    return key, "guide", url, text, f'<p class="item">{text}</p>'.encode(), b"label"


def prepare(*pages):
    metadata = {key: {"domain": urlsplit(url).hostname, "page_type": kind}
                for key, kind, url, *_ in pages}
    return s.candidates(metadata, pages)


def check_inventory(matches, pages):
    # Emulate the synchronous WCXB loop in regions.previous, including URL checks.
    def loop(current, args):
        for _, _, _, url, text, raw, _ in s.pub.old.audit.wcxb(args):
            links, sites, doc = s.pub.old.audit.ids(raw, url)
            for link in links:
                for key in current.indexes["url"].get(link, ()):
                    current.flag(key, "url")
            current.previous(sites, raw, text, s.news.dom_tokens(doc))

    with (patch.object(s.pub.old.audit, "wcxb", return_value=pages) as original,
          patch.object(s.overlap, "prior", side_effect=loop)):
        try:
            s.prior(matches, None)
        finally:
            assert s.pub.old.audit.wcxb is original and not matches.internal_record


class Selection(unittest.TestCase):
    def test_pool(self):
        meta = {key: dict(split="dev", page_type=key) for key in (*s.OTHER, "guide")}
        meta["shared"] = dict(split="test", page_type="guide")
        self.assertEqual(list(s.eligible(meta)), ["guide"])

    def test_self_and_distinct_pages_from_same_site(self):
        a, b = page("1"), page("2")
        matches, rows = prepare(a, b)
        check_inventory(matches, [("dev", *a), ("dev", *b)])
        report = s.finish(matches, rows)
        self.assertEqual(report["retained"], rows)
        self.assertEqual(report["sites"], 1)
        self.assertNotIn("example.org", json.dumps(report))
        self.assertNotIn(a[3], json.dumps(report))

    def test_external_duplicate_is_never_exempt(self):
        a, b = page("1"), page("2")
        for split, key in (("test", "1"), ("dev", "3")):
            matches, rows = prepare(a, b)
            other = (split, key, "guide", "https://other.org/copy", *a[3:])
            check_inventory(matches, [("dev", *a), ("dev", *b), other])
            report = s.finish(matches, rows)
            self.assertEqual(report["retained"], {})
            self.assertIn("prior html", report["excluded"]["1"])
            self.assertIn("prior reference", report["excluded"]["1"])
            self.assertIn("prior overlap on same site", report["excluded"]["2"])

    def test_incomplete_inventory(self):
        for pages in ([], [("dev", *page("1"))] * 2):
            with self.assertRaises(ValueError):
                check_inventory(prepare(page("1"))[0], pages)

    def test_internal_duplicates(self):
        a, b = page("1"), page("2", path="1?sort=asc")
        duplicate = ("3", "guide", "https://other.org/copy", *a[3:])
        excluded = s.finish(*prepare(a, b, duplicate))["excluded"]
        for key in ("1", "2"):
            self.assertIn("internal url", excluded[key])
        for key in ("1", "3"):
            self.assertIn("internal html", excluded[key])
            self.assertIn("internal phrases", excluded[key])

    def test_support_and_reference_length(self):
        short, minimum, shuffled = page("1", count=35), page("2"), page("3")
        shuffled = (*shuffled[:4], " ".join(reversed(shuffled[3].split())).encode(), b"label")
        report = s.finish(*prepare(short, minimum, shuffled))
        self.assertIn("short reference", report["excluded"]["1"])
        self.assertIn("low source support", report["excluded"]["3"])
        self.assertEqual(set(report["retained"]), {"2"})

    def test_technical_domains_and_wire(self):
        pages = [page(str(i), "docs." + domain) for i, domain in enumerate(sorted(s.TECHNICAL))]
        self.assertEqual(s.finish(*prepare(*pages))["retained"], {})
        a = page("1")
        size = len(json.dumps(a[4].decode(), ensure_ascii=False).encode())
        for cap in (size, size - 1):
            with patch.object(s, "WIRE", cap):
                self.assertEqual(bool(s.finish(*prepare(a))["retained"]), cap == size)

    def test_input_digests(self):
        a = page("1")
        data = dict(s.finish(*prepare(a)), revision=s.REV)
        with patch.object(s, "records", return_value=[a]):
            self.assertEqual(list(s.inputs(None, data)), [("1", a[4].decode(), s.tokens(a[3]))])
        with patch.object(s, "records", return_value=[(*a[:-1], b"different")]):
            with self.assertRaises(ValueError):
                list(s.inputs(None, data))


if __name__ == "__main__":
    unittest.main()
