"""Check the allocator comparison without downloading or running a reader."""

import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retention as r


class Profiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref, _ = r.references(Path(__file__).resolve().parents[1] / "all66.json")
        cls.keys = r.selected(cls.ref, False)

    def sample(self):
        runs = []
        for keys, names in r.schedule(self.keys):
            sha = r.p.fingerprint([[k, self.ref["rows"][k]["spider"][4]] for k in keys])
            runs.append([dict(reader="spider", profile=name, wall_ns=100 if name == "default" else 110,
                              pss_kib=20 if name == "default" else 10, rss_kib=30,
                              output_sha256=sha) for name in names])
        return dict(libc="glibc 2.39", platform="Linux-test", cpu=0, profiles=dict(r.PROFILES),
                    reference=r.p.fingerprint(self.ref), rounds=runs)

    def test_rotates_every_profile_through_every_position(self):
        for position in range(len(r.PROFILES)):
            counts = Counter(names[position] for _, names in r.schedule(self.keys))
            self.assertEqual(counts, dict.fromkeys(r.PROFILES, 2))

    def test_cost_and_savings_are_paired(self):
        data = self.sample()
        record = r.summarize(data, self.ref)
        self.assertEqual((record["rounds"], record["pages"]), (8, 388))
        profile = record["results"]["131072"]
        self.assertEqual(profile["pss_kib_lower"], 8)
        self.assertEqual(profile["pss_kib_over_default"], 0.5)
        self.assertEqual(profile["wall_ns_over_default"], 1.1)
        self.assertEqual(profile["wall_ns_lower"], 0)

    def test_wrong_setting_order_or_output_is_rejected(self):
        for change in (lambda d: d["rounds"].pop(),
                       lambda d: d["profiles"].update(default="wrong"),
                       lambda d: d["rounds"][3].reverse(),
                       lambda d: d["rounds"][0][1].update(output_sha256="a" * 64),
                       lambda d: d["rounds"][0][1].update(pss_kib=31),
                       lambda d: d["rounds"][0][1].update(wall_ns=False)):
            data = self.sample()
            change(data)
            with self.assertRaises(ValueError):
                r.summarize(data, self.ref)


if __name__ == "__main__":
    unittest.main()
