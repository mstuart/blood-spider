"""Check framing and report verification without a corpus or executables."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare as c


class CompareTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spider, cls.peer = c.references(c.HERE.parent / "all63.json")

    def test_decode(self):
        self.assertEqual(c.decode("go", b'{"ok":true,"text":"a\\nb"}\n'), "a\nb")
        self.assertEqual(c.decode("spider", b'{"ok":true,"markdown":"# A"}\n'), "# A")
        for bad in (b'{"ok":true,"text":"a"}', b'{"ok":1,"text":"a"}\n',
                    b'{"ok":true,"text":"a","text":"b"}\n', b'{"ok":true,"markdown":"a"}\n',
                    b'{"ok":false,"error":"invalid"}\n', b'{"ok":true,"text":" "}\n'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                c.decode("go", bad)

    def example(self):
        keys = c.selected(self.spider, False)
        self.assertEqual(len(keys), 388)
        data = dict(platform="Linux", python="3.12.14", cpus=[2], passes=[],
                    go_sha256=[c.digest(k) for k in keys])
        for i in range(5):
            order = c.p.page_order(keys, i)
            pair = []
            for reader, ns in (("spider", 100), ("go", 250)):
                sha = c.p.fingerprint([[k, c.digest(k) if reader == "go"
                                        else self.spider["rows"][k]["spider"][4]] for k in order])
                pair.append(dict(reader=reader, wall_ns=ns if i else 10000, output_sha256=sha,
                                 pss_kib=10 if i else 100, rss_kib=100))
            data["passes"].append(pair[::-1] if i in (2, 4) else pair)
        return data

    def test_four_pairs_exclude_warmup(self):
        summary = c.summarize(self.example(), self.spider, self.peer, False)
        self.assertEqual(summary["spider_faster_pairs"], 4)
        self.assertEqual(summary["paired_median_go_ns_over_spider_ns"], 2.5)
        self.assertEqual(summary["spider"]["median_wall_ns"], 100)
        self.assertEqual(summary["go"]["median_pss_kib"], 10)

    def test_no_mixing_allocator_profiles(self):
        data = self.example()
        with self.assertRaises(ValueError):
            c.summarize(data, self.spider, self.peer, False, True)
        data["spider_glibc_tunables"] = c.TRIM
        with self.assertRaises(ValueError):
            c.summarize(data, self.spider, self.peer, False)
        summary = c.summarize(data, self.spider, self.peer, False, True)
        self.assertEqual(summary["spider_glibc_tunables"], c.TRIM)

    def test_reject_drift(self):
        for change in (lambda d: d["passes"].pop(),
                       lambda d: d["passes"][2].reverse(),
                       lambda d: d["go_sha256"].reverse(),
                       lambda d: d["passes"][0][0].update(output_sha256="0" * 64),
                       lambda d: d["passes"][1][1].update(pss_kib=101),
                       lambda d: d["passes"][1][0].update(wall_ns=0)):
            data = self.example()
            change(data)
            with self.assertRaises(ValueError):
                c.summarize(data, self.spider, self.peer, False)


if __name__ == "__main__":
    unittest.main()
