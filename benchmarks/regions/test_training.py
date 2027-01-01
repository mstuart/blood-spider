"""Check the training boundary with pinned manifests and synthetic pages, offline."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import training
from training import digest


def page(key, host="shop.example.co.uk"):
    return digest(key), {
        "url": f"https://{host}/item",
        "html": f'<p cc-select="yes"><marked-text>{key}</marked-text> price</p>',
        "main_html": f"<p>{key} price</p>",
    }


class Training(unittest.TestCase):
    def test_locked_inventories(self):
        excluded, groups = training.inventory()
        self.assertEqual([len(group) for group in groups], [5593, 176, 212])
        self.assertEqual([len({row[0] for row in g.values()}) for g in groups], [4611, 158, 147])
        allowed = {key for key, reasons in excluded.items() if reasons == ["prior site"]}
        self.assertEqual(len(allowed), 939)
        for group in groups:
            self.assertTrue(allowed.isdisjoint(group))

    def test_only_exact_reason_and_no_selection_hints(self):
        source = [page(key) for key in ("Missing", "Two", "Other", "Empty", "Allowed")]
        excluded = {
            digest("Two"): ["prior site", "prior html"],
            digest("Other"): ["prior overlap on same site"],
            digest("Empty"): [],
            digest("Allowed"): ["prior site"],
        }
        with (
            patch.object(training.screen, "pages", return_value=iter(source)),
            patch.object(training, "inventory", return_value=(excluded, ({}, {}, {}))),
        ):
            self.assertEqual(
                list(training.pages("unused")),
                [(digest("Allowed"), "<html><body><p>Allowed price</p></body></html>", ["allowed", "price"])],
            )

    def test_every_group_blocks_subdomains_ids_and_html(self):
        source = [
            page("subdomain", "cdn.shop.example.co.uk"),
            page("same-id", "example.org"),
            page("same-html", "example.net"),
            page("different", "example.com"),
        ]
        excluded = {key: ["prior site"] for key, _ in source}
        blocked = {digest("same-id"): [digest("example.co.uk"), digest(source[2][1]["html"])]}
        for i in range(3):
            groups = [{}, {}, {}]
            groups[i] = blocked
            with self.subTest(group=i):
                row, = training.select(source, excluded, groups)
                self.assertEqual(row[:2], (digest("different"), digest("example.com")))

    def test_domain_methods_must_agree(self):
        row = page("disagreement")
        with (
            patch.object(training.screen.old.audit, "extract_domain", side_effect=["example.org", "example.net"]),
            self.assertRaisesRegex(ValueError, "ambiguous training site"),
        ):
            list(training.select([row], {row[0]: ["prior site"]}, []))

    def test_wrong_source_and_manifests(self):
        with self.assertRaisesRegex(ValueError, "wrong source digest"):
            next(training.pages(__file__))
        for target, field in ((training, "REGIONS"), (training.articles, "PIN")):
            with patch.object(target, field, digest("changed")), self.assertRaisesRegex(ValueError, "manifest"):
                training.inventory()

    def test_report_locks_sites_html_and_tokens(self):
        key = digest("id")
        records = [(key, digest("site"), "clean", ["words"])]
        expected = training.screen.news.commitment(
            {key: [digest("site"), digest("clean"), training.screen.news.commitment(["words"])]}
        )
        with patch.object(training, "records", return_value=records), patch.object(training, "TRAINING", expected):
            self.assertEqual(training.report("unused"), {"pages": 1, "sites": 1, "commitment": expected})
            records[0][-1].append("change")
            with self.assertRaisesRegex(ValueError, "training membership"):
                training.report("unused")


if __name__ == "__main__":
    unittest.main()
