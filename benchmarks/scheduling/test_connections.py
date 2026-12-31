"""Check same-binary scheduling with synthetic measurements and a tiny loopback client."""

from collections import Counter
from copy import deepcopy
from itertools import permutations
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test import trial
import connections as c

DIGEST = "a" * 64
FLAGS = {"rolling": ["--rolling"], "per_worker": ["--rolling-per-worker"], "fixed": []}


def synthetic(profile):
    count = c.s.PROFILES[profile][0]
    site = SimpleNamespace(url="http://127.0.0.1:8123", pages=range(count))
    expected = c.s.reference.expected(site.url, count)[0]
    rows = []
    for i, case in c.plan(profile):
        row = trial(profile, expected, i, "plain", case)
        row["binary_sha256"] = DIGEST
        row["args"] = c.s.command(site, "window16", {"spider": "ignored"})[1:] + FLAGS[case]
        if case == "per_worker":
            row["cpu_us"] = 1000 if i < 8 else 4000
        if case == "rolling":
            row["cpu_us"] = 2000 if i < 4 else 4000
        rows.append(row)
    return dict(origin=site.url, fixture=list(c.s.fingerprint(*c.s.PROFILES[profile])),
                rows=rows, summary=c.summary(rows))


class Connections(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "linux", "requires Linux timer")
    def test_flags_reach_timed_child(self):
        # The stand-in prints the actual arguments. Check the hash captured by
        # the regular timer, independently of the runner's recorded arguments.
        with TemporaryDirectory() as tmp, c.s.origin("http", None, {"/": b"index"}) as site:
            client = Path(tmp) / "client"
            client.write_text(f"""#!{sys.executable} -I
import http.client, json, sys
from urllib.parse import urlsplit
server = http.client.HTTPConnection(urlsplit(sys.argv[2]).netloc, timeout=2)
for path in ["/robots.txt", "/"]:
    server.request("GET", path)
    server.getresponse().read()
server.close()
print(json.dumps(sys.argv[1:]))
print("done")
""")
            client.chmod(0o700)
            base = c.s.command(site, "window16", {"spider": client})[1:]
            for mode, flags in FLAGS.items():
                row = c.trial(site, "small", 0, mode, client, c.s.network.environment())
                self.assertEqual(row["args"], base + flags)
                stream = json.dumps(base + flags) + "\ndone\n"
                self.assertEqual(row["output_sha256"], c.s.network.sha(stream.encode()))
                self.assertEqual((row["rows"], row["requests"], row["connections"]), (2, 2, 1))

    def test_full_report(self):
        report = dict(config=c.config(), python="3.12", linux="6", machine="x86_64",
                      version="spider 0.36.0", sha256=DIGEST,
                      groups={name: synthetic(name) for name in c.s.PROFILES})
        self.assertEqual(c.verify(json.loads(c.p.canonical(report))), 144)
        for profile, group in report["groups"].items():
            rows = group["rows"]
            orders = [tuple(r["case"] for r in rows if r["round"] == i) for i in range(12)]
            self.assertEqual(Counter(orders), Counter({order: 2 for order in permutations(FLAGS)}))
            self.assertEqual(set(orders[:6]), set(orders[6:]))
            result = group["summary"]
            self.assertEqual(result["rounds_without_quota_events"], 6)
            self.assertEqual(result["per_worker_over_rolling"]["cpu_ms"],
                             {"ratio": .5, "lower": 8, "equal": 4})
            self.assertEqual(result["per_worker_over_fixed"]["child_ms"]["equal"], 12)
        report["config"]["sources"]["connections"] = "e" * 64
        with self.assertRaisesRegex(ValueError, "runner or settings changed"):
            c.verify(report)

    def test_reject_tampered_rows(self):
        original = synthetic("sparse")
        for edit in ("flag", "args", "order", "missing", "digest", "mode", "count", "ratio"):
            with self.subTest(edit=edit):
                group = deepcopy(original)
                rows = group["rows"]
                row = next(r for r in rows if r["case"] == "per_worker")
                if edit == "flag":
                    row["args"][-1] = "--rolling"
                elif edit == "args":
                    row["args"].extend(["--jobs", "16"])
                elif edit == "order":
                    rows[0], rows[1] = rows[1], rows[0]
                elif edit == "missing":
                    rows.pop()
                elif edit == "digest":
                    row["binary_sha256"] = "b" * 64
                elif edit == "mode":
                    row["case"] = "rolling"
                elif edit == "count":
                    row["connections"] = 5
                else:
                    group["summary"]["per_worker_over_rolling"]["cpu_ms"]["ratio"] = 1
                with self.assertRaises(ValueError):
                    c.verify_group("sparse", group, DIGEST)


if __name__ == "__main__":
    unittest.main()
