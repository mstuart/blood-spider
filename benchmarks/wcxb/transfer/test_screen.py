"""Check selection with synthetic Git entries and pages. No corpus or reader access."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from wcxb.transfer import inventory as inv
from wcxb.transfer import screen as s


def stems(start, stop):
    return {f"{k:04d}" for k in range(start, stop)}


class Inventory(unittest.TestCase):
    def setUp(self):
        self.groups = stems(0, 257), stems(257, 331)
        shared = stems(0, 79) | stems(257, 285) | stems(331, 363)
        self.objects = {(split, k): [f"{int(k):040x}", "a" * 40]
                        for split, keys in (("test", stems(0, 511)), ("dev", shared | stems(1000, 2358)))
                        for k in keys}
        self.rows = {k: self.objects["test", k] for k in stems(363, 511)}

    def test_tree(self):
        html = f"100644 blob {'b' * 40}\ttest/html/002.html.gz"
        label = f"100644 blob {'a' * 40}\ttest/ground-truth/002.json"
        self.assertEqual(inv.tree([label, html]), {("test", "002"): ["b" * 40, "a" * 40]})
        for lines in ([html], [html, label, html], [label, html.replace("html.gz", "json")],
                      [label, html.replace("100644", "120000")]):
            with self.assertRaises(ValueError):
                inv.tree(lines)

    def test_tree_only(self):
        lines = []
        for (split, key), (oid, label) in self.objects.items():
            lines.extend((f"100644 blob {oid}\t{split}/html/{key}.html.gz",
                          f"100644 blob {label}\t{split}/ground-truth/{key}.json"))
        with (patch.object(inv, "PINS", inv.commitments(self.rows)),
              patch.object(inv, "groups", return_value=self.groups),
              patch.object(inv.subprocess, "check_output", return_value="\n".join(lines)) as git):
            self.assertEqual(inv.inventory("mock"), (self.objects, self.rows))
            git.assert_called_once()
            self.assertEqual(git.call_args.args[0][-3:], ["ls-tree", "-r", inv.REV])

    def test_drift(self):
        pins = inv.commitments(self.rows)
        with patch.object(inv, "PINS", pins):
            self.assertEqual(inv.select(self.objects, *self.groups), self.rows)
            for split, k, i in (("dev", "0001", 0), ("test", "0400", 0), ("test", "0400", 1)):
                obj = dict(self.objects)
                obj[split, k] = self.objects[split, k].copy()
                obj[split, k][i] = "c" * 40
                with self.assertRaises(ValueError):
                    inv.select(obj, *self.groups)
            articles, collections = self.groups
            with self.assertRaises(ValueError):
                inv.select(self.objects, (articles - {"0100"}) | {"0400"}, collections)

    def test_index_precedence(self):
        records = {k: dict(split="test" if ("test", k) in self.objects else "dev",
                           page_type="service" if k in self.rows else "article") for _, k in self.objects}
        self.assertEqual(s.pool(self.objects, self.rows, records).keys(), self.rows.keys())
        for k, change in (("0001", {"split": "dev"}), ("0400", {"page_type": "listing"})):
            with self.assertRaises(ValueError):
                s.pool(self.objects, self.rows, {**records, k: {**records[k], **change}})

    def test_synthetic_audit(self):
        records = {k: dict(split="test" if ("test", k) in self.objects else "dev",
                           page_type="service" if k in self.rows else "article", domain="example.org")
                   for _, k in self.objects}
        index = json.dumps({"files": records}).encode()

        def source(repo, selected=None):
            for split, k in sorted(self.objects):
                if selected is not None and (split != "test" or k not in selected):
                    continue
                if split == "test" and k in self.rows:
                    yield page(k)
                else:
                    yield split, k, "article", "https://example.net", "", b"<p>old</p>", b"old"

        with (patch.object(s, "sys", version_info=(3, 12)),
              patch.object(s.mixed.pub.old, "checked_versions"),
              patch.object(inv, "inventory", return_value=(self.objects, self.rows)),
              patch.object(s.subprocess, "check_output", return_value=index),
              patch.object(s.mixed.preselect, "INDEX", s.digest(index)),
              patch.object(s.history.audit, "wcxb", source),
              patch.object(s.history, "prior", check_prior)):
            result = s.audit(SimpleNamespace(wcxb="mock"))
        self.assertEqual(result["retained"].keys(), self.rows.keys())
        self.assertEqual(result["sites"], 1)
        self.assertFalse(result["l3s_gn1_checked"])
        self.assertEqual(result["external_records"], 14_928)


def page(k):
    text = " ".join(f"token{k}x{i}" for i in range(36))
    return "test", k, "service", f"https://example.org/{k}", text, f"<p>{text}</p>".encode(), b"label"


def check_prior(matches, args):
    for _, _, _, url, text, raw, _ in s.history.audit.wcxb(args):
        links, sites, doc = s.history.audit.ids(raw, url)
        for link in links:
            for k in matches.indexes["url"].get(link, ()):
                matches.flag(k, "url")
        matches.previous(sites, raw, text, s.mixed.news.dom_tokens(doc))


class Screen(unittest.TestCase):
    def setUp(self):
        self.a, self.b = page("01"), page("02")
        self.meta = {k: dict(domain="example.org", page_type="service") for k in ("01", "02")}

    def screen(self, candidates, prior, extra=()):
        with patch.object(s.history.audit, "wcxb", return_value=candidates):
            matches, rows = s.mixed.candidates(self.meta, s.pages(None, self.meta))
        pairs = {item[:2] for item in candidates} | set(extra)
        with (patch.object(s.history.audit, "wcxb", return_value=prior) as original,
              patch.object(s.history, "prior", side_effect=check_prior)):
            try:
                counts = s.prior(matches, rows, pairs, None)
            finally:
                self.assertIs(s.history.audit.wcxb, original)
                self.assertFalse(matches.internal_record)
        self.assertEqual(sum(counts.values()), 15_076 - len(rows))
        return s.mixed.finish(matches, rows)

    def test_pins(self):
        self.assertEqual(s.helper_hash(), s.HELPER_PIN)
        self.assertIs(s.history.audit, s.mixed.pub.old.audit)
        self.assertEqual(s.history.PRIOR["technical"], 46)
        self.assertEqual(sum(s.history.PRIOR.values()) - 148, 14_928)

    def test_self_only(self):
        pages = [self.a, self.b]
        report = self.screen(pages, pages)
        self.assertEqual(set(report["retained"]), self.meta.keys())
        self.assertEqual(report["sites"], 1)
        self.assertNotIn("example.org", json.dumps(report))
        self.assertNotIn(self.a[4], json.dumps(report))

    def test_replay_inputs(self):
        from wcxb.transfer import compare

        pages = [self.a, self.b]
        kept = self.screen(pages, pages)["retained"]
        with (patch.object(inv, "inventory"), patch.object(s.history.audit, "wcxb", return_value=pages)):
            frames, refs = compare.mixed.frames(compare.inputs(None, kept), kept)
            self.assertEqual(set(frames), kept.keys())
            self.assertEqual(len(refs["01"]), 36)
            pages[1] = (*self.b[:-1], b"changed")
            with self.assertRaises(ValueError):
                list(compare.inputs(None, kept))

    def test_external_copy(self):
        pages = [self.a, self.b]
        for pair in (("dev", "01"), ("test", "03")):
            other = (*pair, "service", "https://example.net/other", *self.a[4:])
            report = self.screen(pages, [self.a, other, self.b], [pair])
            self.assertEqual(report["retained"], {})
            self.assertIn("prior html", report["excluded"]["01"])
            self.assertIn("prior overlap on same site", report["excluded"]["02"])

    def test_candidate_duplicates(self):
        pages = [self.a, (*self.b[:4], *self.a[4:])]
        report = self.screen(pages, pages)
        for k in self.meta:
            self.assertIn("internal phrases", report["excluded"][k])
            self.assertIn("internal html", report["excluded"][k])

    def test_fail_closed(self):
        pages = [self.a, self.b]
        for prior in ([self.a], [*pages, self.a], [self.a, (*self.b[:-1], b"changed")]):
            with self.assertRaises(ValueError):
                self.screen(pages, prior)
        for item in (("dev", *self.a[1:]), (*self.a[:2], "article", *self.a[3:])):
            with self.assertRaises(ValueError):
                self.screen([item, self.b], pages)


if __name__ == "__main__":
    unittest.main()
