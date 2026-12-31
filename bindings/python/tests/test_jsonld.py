import os
import unittest
from decimal import Decimal

from blood_spider import JsonLdIssue, JsonLdReport, Page, Spider, SpiderError


class JsonLdTest(unittest.TestCase):
    def test_native_jsonld(self):
        spider = Spider()
        html = '<script type="application/ld+json">{"offers":{"@type":"Offer","price":9.25}}</script>'
        partial = '<script type="application/ld+json">bad</script>' + html
        self.assertEqual(spider.jsonld(html).items[0].pointer, "")
        pages = spider.jsonld_many([html, partial, "", "x" * 2097153, html], type_name="Offer")
        self.assertEqual([page.ok for page in pages], [True, False, False, False, True])
        self.assertEqual(pages[0], pages[-1])
        self.assertEqual(pages[1].unwrap(), spider.jsonld(partial, type_name="Offer"))
        self.assertEqual(pages[1].unwrap().items[0].pointer, "/offers")
        self.assertEqual(pages[1].unwrap().issues, [JsonLdIssue(1, "invalid_json")])
        self.assertEqual(pages[2].unwrap(), JsonLdReport(0, [], []))
        self.assertEqual(pages[3], Page(False, error="limit"))

    def test_jsonld_options(self):
        for invalid in ("", " Offer", "X ", "--type", "a\0", "é" * 4097, 7):
            with self.assertRaises((ValueError, TypeError)):
                Spider("missing").jsonld_many([], type_name=invalid)

    @unittest.skipUnless(os.getenv("SPIDER_JSONLD_BIN"), "requires protocol fixture")
    def test_jsonld_protocol(self):
        spider = Spider(os.environ["SPIDER_JSONLD_BIN"])
        self.assertEqual(spider.jsonld("root").items[0].pointer, "")
        self.assertEqual(spider.jsonld_many([]), [])
        names = ["good", "partial", "limit", "empty", "good"]
        pages = spider.jsonld_many(iter(names), type_name="Offer")
        self.assertEqual([page.ok for page in pages], [True, False, False, False, True])
        self.assertEqual(pages[0], pages[4])
        report = pages[1].unwrap()
        self.assertEqual(report.scripts, 2)
        self.assertEqual(report.items[0].script, 2)
        self.assertEqual(report.items[0].pointer, "/a~1b/~0")
        self.assertEqual(report.items[0].value["price"], Decimal("9.25"))
        self.assertIsInstance(report.items[0].value["price"], Decimal)
        self.assertEqual(report.issues, [JsonLdIssue(1, "invalid_json")])
        self.assertEqual(pages[2], Page(False, error="limit"))
        self.assertEqual(pages[3].unwrap(), JsonLdReport(0, [], []))
        self.assertEqual(spider.jsonld("unsafe").items[0].value["codes"], [2**53 + 1])
        with self.assertRaisesRegex(SpiderError, "limit"):
            spider.jsonld("limit")
        for case in ("count", "pointer", "script", "duplicate", "value", "conflict",
                     "reason", "oversize", "extra", "status", "wrong-exit", "missing"):
            with self.subTest(case=case), self.assertRaises(SpiderError):
                spider.jsonld_many([case])
