"""Offline checks of the Offer fixtures, recorded observations and summaries."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import unittest

if __package__:
    from . import run
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import run


def archive():
    return json.loads(run.ARCHIVE.read_bytes(), object_pairs_hook=run.unique)


class OfferWrappers(unittest.TestCase):
    def test_fixtures(self):
        inputs = run.fixtures()
        self.assertEqual(sha256(run.encoded(inputs).encode()).hexdigest(),
                         "5dce37d5ad30f4c02e9d53e7585249cb15e669ca51078acb724613335440b907")
        pages = inputs["pages"]
        self.assertEqual(len(pages), 72)
        self.assertEqual(len(set(pages.values())), 72)
        self.assertEqual(pages["both.original.unchanged"],
                         '<article data-slot="1" itemscope itemtype="https://schema.org/Offer">'
                         '<div><b class="price" itemprop="price">29.00</b></div>'
                         '<div><meta itemprop="priceCurrency" content="USD"></div>'
                         '<span class="stock">8</span></article>')
        for layout, training in inputs["training"].items():
            original = pages[layout + ".original.unchanged"]
            self.assertEqual(training, {"27": original.replace("29.00", "27.00"), "29": original})
            for change in run.CONTROLS + run.FAILURES:
                self.assertEqual(pages[f"{layout}.renamed.{change}"],
                                 pages[f"{layout}.original.{change}"].replace('class="price"', 'class="new"'))

    def test_frame(self):
        row = dict(key="1", ok=False, data=dict(slot="1", price=None, stock=8),
                   status=dict(slot="ok", price="candidate", stock="ok"))
        self.assertEqual(run.unpack(dict(ok=False, rows=[row])), ["candidate", None, 8])
        for rows in ([], [row, row], [dict(row, key="2")], [dict(row, ok=True)],
                     [dict(row, data=dict(row["data"], price=29))],
                     [dict(row, data=dict(row["data"], stock=8.0))],
                     [dict(row, status=dict(row["status"], stock="drift"))]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                run.unpack(dict(ok=False, rows=rows))
        with self.assertRaisesRegex(ValueError, "publication status"):
            run.unpack(dict(ok=True, rows=[row]))

    def test_archive(self):
        report = archive()
        self.assertEqual(report["builds"]["previous"]["version"], "spider 0.57.0")
        self.assertEqual(report["builds"]["current"]["version"], "spider 0.58.0")
        summary = run.verify(report)
        self.assertEqual(len(summary), 14)
        for method, counts in summary.items():
            previous = method.startswith("previous.")
            default = method.endswith(".default")
            with self.subTest(method=method):
                self.assertEqual(counts["stock_ok"], 72)
                self.assertEqual(counts["valid_published"], 12 if default else 24)
                self.assertEqual(counts["valid_candidate"], 12 if default else 0)
                self.assertEqual(counts["unsafe_candidate"], 18 if previous and default else 0)
                if method.startswith("lxml."):
                    self.assertEqual(counts["unsafe_published"], 48 if method == "lxml.numeric" else 0)
                    self.assertEqual(counts["rejected"], 48 if method == "lxml.usd" else 0)
                else:
                    unsafe = 18 if default else 36
                    self.assertEqual(counts["unsafe_published"], unsafe if previous else 0)
                    self.assertEqual(counts["drift"], 12 if previous else 48)

    def test_tampering(self):
        for path, value in (
            ("fixtures_sha256", "0" * 64),
            ("cases/direct.original.unchanged/lxml.numeric", ["returned", 31.0, 8]),
            ("cases/metadata.original.duplicate/lxml.usd", ["returned", 29.0, 8]),
            ("cases/both.original.updated/current.baseline.default", ["ok", 29.0, 8]),
            ("cases/amount.renamed.jpy/current.memory.recover_75", ["drift", 29.0, 8]),
            ("cases/metadata.renamed.hidden/migration.memory.default", ["candidate", None, 8]),
            ("cases/both.original.blank/previous.memory.default", ["ok", 29.0, 7]),
            ("summary/current.baseline.default/drift", 48.0),
        ):
            report = archive()
            *keys, field = path.split("/")
            target = report
            for key in keys:
                target = target[key]
            target[field] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                run.verify(report)
        report = archive()
        del report["cases"]["both.renamed.short"]["previous.memory.default"]
        with self.assertRaisesRegex(ValueError, "wrong methods"):
            run.verify(report)
        del report["cases"]["both.renamed.short"]
        with self.assertRaisesRegex(ValueError, "wrong pages"):
            run.verify(report)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            json.loads('{"price":29,"price":31}', object_pairs_hook=run.unique)

    def test_cli(self):
        output = subprocess.check_output([sys.executable, "-IBS", run.__file__, "--verify"], timeout=10)
        self.assertEqual(json.loads(output), archive()["summary"])


if __name__ == "__main__":
    unittest.main()
