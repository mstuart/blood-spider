import json
import subprocess
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from blood_spider import Spider, SpiderError


EXAMPLES = Path(__file__).resolve().parents[3] / "examples"
RULE = EXAMPLES / "product.json"
PRICES = ("123456789012345.68", "123456789012345.69")


class LinesTest(unittest.TestCase):
    def test_extract_lines_preserve_prices_review_and_errors(self):
        template = (EXAMPLES / "original.html").read_text(encoding="utf-8")
        pages = [template.replace("29.00", price) for price in (*PRICES, "invalid")] + [""]
        spider = Spider()
        lines = spider.extract_lines(iter(pages), schema=RULE)
        self.assertEqual(len(lines), len(pages))
        self.assertTrue(all("\n" not in line for line in lines))
        replies = [json.loads(line, parse_float=Decimal) for line in lines]
        self.assertEqual([reply["ok"] for reply in replies], [True, True, False, False])
        self.assertEqual([reply["rows"][0]["data"]["price"] for reply in replies[:2]],
                         list(map(Decimal, PRICES)))
        review = replies[2]["rows"][0]
        self.assertEqual(review["status"]["price"], "invalid")
        self.assertIsNone(review["data"]["price"])
        self.assertEqual(replies[3], {"ok": False, "error": "no_rows"})
        self.assertEqual(spider.extract_lines([], schema=RULE), [])
        with spider.extract_session(schema=RULE) as session:
            with self.assertRaises(ValueError):
                session.extract_lines([""] * 1001)
            self.assertEqual(session.extract_lines(iter(pages)), lines)
            self.assertIsInstance(session.extract(pages[0])[0].data["price"], float)
            self.assertEqual(session.extract_lines([]), [])
        with self.assertRaisesRegex(SpiderError, "closed"):
            session.extract_lines([])

    def test_jsonld_lines_preserve_long_integers_and_decimal_scale(self):
        digits = "9" * 4301
        html = ('<script type="application/ld+json">{"offers":{"@type":"Offer","price":9.2500,'
                '"id":' + digits + '}}</script>')
        pages = [html, '<script type="application/ld+json">bad</script>' + html, "", "x" * 2097153]
        spider = Spider()
        lines = spider.jsonld_lines(iter(pages), type_name="Offer")
        self.assertTrue(all("\n" not in line for line in lines))
        self.assertIn('"id":' + digits, lines[0])
        self.assertIn('"price":9.2500', lines[0])
        replies = [json.loads(line, parse_int=str) for line in lines]
        self.assertEqual([reply["ok"] for reply in replies], [True, False, False, False])
        self.assertEqual(replies[0]["jsonld"]["items"][0]["pointer"], "/offers")
        self.assertEqual(replies[1]["jsonld"]["issues"][0]["reason"], "invalid_json")
        self.assertEqual(replies[2]["jsonld"]["items"], [])
        self.assertEqual(replies[3]["error"], "limit")
        self.assertEqual(spider.jsonld_lines([]), [])
        with spider.jsonld_session(type_name="Offer") as session:
            with self.assertRaises(TypeError):
                session.jsonld_lines(html)
            self.assertEqual(session.jsonld_lines(pages), lines)
            item = session.jsonld(html.replace(digits, "1")).items[0]
            self.assertIsInstance(item.value["price"], Decimal)
            self.assertEqual(session.jsonld_lines([]), [])
        with self.assertRaisesRegex(SpiderError, "closed"):
            session.jsonld_lines([])

    def test_exact_reply_and_strict_validation(self):
        # Whitespace, escapes, and numeric spellings must survive intact.
        line = (' {"ok":true, "rows":[{"key":"\\u0041","ok":true,"data":{"n":'
                + "7" * 4301 + '},"status":{"n":"ok"}}]} ')

        def extract(reply, code=0):
            proc = subprocess.CompletedProcess([], code, (reply + "\n").encode(), b"")
            with patch("blood_spider._execute", return_value=proc):
                return Spider().extract_lines(["x"], schema="s")

        self.assertEqual(extract(line), [line])
        with self.assertRaisesRegex(SpiderError, "exit status"):
            extract(line, 1)
        for bad in (
            line.replace('"n":"ok"', '"n":"recovered"'),
            line.replace('"n":"ok"', '"n":"drift"'),
            line.replace('"n":"ok"', '"n":"ok","n":"ok"'),
            line.replace('"n":"ok"', '"n":1234'),
            line.replace('"key":"\\u0041"', '"key":12'),
            line.replace("7" * 4301, "NaN"),
            line.replace("7" * 4301, "[]"),
            line.replace('"ok":true', '"ok":false', 1),
        ):
            with self.assertRaisesRegex(SpiderError, "invalid extract reply"):
                extract(bad)

    def test_only_jsonld_payload_numbers_can_be_unbounded(self):
        line = ('{"ok":true,"jsonld":{"scripts":1,"items":[{"script":1,"pointer":"",'
                '"value":{"scores":[-0,1e999999999999999999999]}}],"issues":[]}}')

        def read(reply):
            proc = subprocess.CompletedProcess([], 0, (reply + "\n").encode(), b"")
            with patch("blood_spider._execute", return_value=proc):
                return Spider().jsonld_lines(["x"])

        self.assertEqual(read(line), [line])
        for bad in (
            line.replace('"scripts":1', '"scripts":' + "8" * 4301),
            line.replace('"script":1', '"script":1.0'),
            line.replace('"script":1', '"script":1e0'),
            line.replace('-0,', 'Infinity,'),
        ):
            with self.assertRaisesRegex(SpiderError, "invalid jsonld reply"):
                read(bad)

    def test_options_checked_before_startup(self):
        with patch("blood_spider.subprocess.Popen") as spawn:
            with self.assertRaises(ValueError):
                Spider().extract_lines([], schema="s", recover_at=80)
            with self.assertRaises(ValueError):
                Spider().jsonld_lines([], type_name="")
            spawn.assert_not_called()
