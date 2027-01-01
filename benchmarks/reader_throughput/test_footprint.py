"""Offline unit tests for the resident Python readers' retained memory samples."""

import copy
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import footprint as f


class Footprint(unittest.TestCase):
    def test_frames(self):
        body = "é\n\0a".encode()
        stream = io.BytesIO(body + b"x")
        self.assertEqual(f.reply(stream, len(body), lambda s: (None, s)), ("ok", f.digest(body)))
        self.assertEqual(stream.read(), b"x")
        with self.assertRaises(EOFError):
            f.reply(stream, 1, lambda s: (None, s))
        for status, value in [("empty", " \n"), ("none", ""), ("error", "")]:
            def read(html):
                return None if status == "empty" else status, value

            self.assertEqual(f.reply(io.BytesIO(body), len(body), read), (status, f.digest(value)))

    def test_proc(self):
        raw = "001-999 ---p [rollup]\nRss:  212 kB\nPss: 91 kB\nPss_File: 8 kB\n"
        with patch.object(Path, "read_text", return_value=raw):
            self.assertEqual(f.rollup(3), dict(rss_kib=212, pss_kib=91))

    def test_reference(self):
        with self.assertRaises(ValueError):
            f.reference(HERE / "large.json", False)
        report = f.reference(HERE / "prose.json", True)
        self.assertEqual(len(f.passes(report, True)["after_second_pass"]), 4)

    def test_pairs(self):
        report = f.reference(HERE / "prose.json", False)
        orders = f.passes(report, False)
        pairs = []
        for i, worker in enumerate([50, 3, 2, 18]):
            pair = []
            for name in f.p.READERS:
                trial = dict(reader=name)
                for stage, keys in orders.items():
                    stamp = f.p.commitment(keys, report["rows"], name)
                    trial[stage] = dict(outputs_sha256=stamp, python=dict(rss_kib=150, pss_kib=100))
                    if name == "spider":
                        trial[stage]["worker"] = dict(rss_kib=worker + 5, pss_kib=worker)
                pair.append(trial)
            pairs.append(pair if i % 2 == 0 else pair[::-1])
        data = dict(python="3.12.14", platform="Linux-test", pairs=pairs)
        summary = data["summary"] = f.summarize(data, report, False)
        f.verify(data, report, False)
        self.assertEqual(summary["pages"], 97)
        totals = summary["median_retained"]
        self.assertEqual(totals["spider"]["after_second_pass"], dict(rss_kib=165.5, pss_kib=110.5))
        self.assertEqual(totals["trafilatura"]["after_warmup"], dict(rss_kib=150, pss_kib=100))
        for mutate in (
            lambda ps: ps.pop(),
            lambda ps: ps[1].reverse(),
            lambda ps: ps[0][0].pop("first_reply"),
            lambda ps: ps[0][0]["after_second_pass"].pop("worker"),
            lambda ps: ps[0][1]["after_warmup"].update(worker=dict(rss_kib=5, pss_kib=4)),
            lambda ps: ps[1][0]["first_reply"]["python"].update(pss_kib=True),
            lambda ps: ps[2][0]["after_warmup"]["worker"].update(pss_kib=200),
            lambda ps: ps[2][0]["after_warmup"].update(outputs_sha256=f.digest("drift")),
        ):
            broken = copy.deepcopy(data)
            mutate(broken["pairs"])
            with self.assertRaises(ValueError):
                f.summarize(broken, report, False)
        with self.assertRaises(ValueError):
            f.verify(data, report, True)
        pairs[0][0]["first_reply"]["python"]["rss_kib"] += 1  # unchanged median
        with self.assertRaises(ValueError):
            f.verify(data, report, False)


if __name__ == "__main__":
    unittest.main()
