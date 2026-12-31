"""Exercise the verifier without sockets, CLI binaries or real measurements."""

import copy
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure as m


def synthetic():
    data = {
        "config": m.config(),
        "rounds": 6,
        "binaries": {"spider": "a" * 64, "pool": "b" * 64},
        "spider": "spider 0.27.0",
        "python": "3.12.14",
        "linux": "test",
        "machine": "test",
        "aiohttp": "test",
        "lxml": "test",
        "groups": {},
    }
    for scheme, cases in m.MODES.items():
        url = scheme + "://127.0.0.1:8020"
        dims = m.WORKS["test"]
        count = dims[0]
        checked = m.semantic([(url + path, f"Title {i}") for i, path in enumerate(m.network.fixture(count))])
        rows = []
        for i, case in m.schedule(cases, 6):
            helper = scheme == "https" and case != "peer"
            seen = [[5, 10, 0, 12, 1], [7, 5, 8, 16, 2]] if helper else [[5, 8, 0, 9, 1]]
            rows.append(
                {
                    "case": case,
                    "round": i,
                    "elapsed_ns": 10000,
                    "active_ns": 9000,
                    "maxrss_kib": 12,
                    "requests": count + 1,
                    "connections": 4,
                    "rows": count,
                    "semantic_sha256": checked,
                    "output_sha256": "d" * 64,
                    "quota_hits": 0,
                    "samples": seen,
                    "tree_pss_kib": 13 if helper else 8,
                    "complete_samples": 1,
                }
            )
        data["groups"]["test/" + scheme] = {
            "origin": url,
            "fixture": list(m.fingerprint(*dims)),
            "summary": m.summary(rows, scheme),
            "rows": rows,
        }
    return data


class Checks(unittest.TestCase):
    def test_private_session(self):
        with (
            patch.object(m.watch.os, "getpid", return_value=6),
            patch.object(m.watch.os, "getsid", side_effect={0: 6, 7: 6, 8: 6, 10: 4}.get),
            patch.object(m.watch.os, "listdir", return_value=["6", "7", "8", "self", "10"]),
        ):
            self.assertEqual(m.watch.members(), {7, 8})

    def test_coverage(self):
        url = "http://127.0.0.1:8011"
        pages = m.network.fixture(4)
        site = SimpleNamespace(
            url=url,
            pages=pages,
            clients=[(path, i % 4, 1) for i, path in enumerate([m.network.ROBOTS, *pages])],
        )
        lines = [
            json.dumps(
                {
                    "source": url + path,
                    "ok": True,
                    "data": {"value": f"Title {i}"},
                    "checks": [{"status": "ok", "confidence": 100, "value": f"Title {i}"}],
                }
            )
            for i, path in enumerate(pages)
        ]

        def check(case):
            return m.check_output(site, case, "\n".join(lines).encode())

        check("rolling")
        lines.reverse()
        check("peer")
        with self.assertRaisesRegex(ValueError, "ordered"):
            check("window16")
        lines.reverse()
        site.clients[0], site.clients[1] = site.clients[1], site.clients[0]
        with self.assertRaisesRegex(ValueError, "request"):
            check("peer")
        site.clients[0], site.clients[1] = site.clients[1], site.clients[0]
        site.clients[-1] = site.clients[-2]
        with self.assertRaisesRegex(ValueError, "request"):
            check("rolling")

    @patch.object(m, "WORKS", {"test": (8, 10)})
    def test_tampering(self):
        data = synthetic()
        self.assertEqual(m.verify(data), 36)
        for key, value in [
            ("connections", 5),
            ("requests", 8),
            ("rows", 7),
            ("round", 1),
            ("output_sha256", "a" * 64),
            ("semantic_sha256", "b" * 64),
            ("active_ns", 10001),
            ("quota_hits", -1),
            ("maxrss_kib", 0),
            ("tree_pss_kib", 18),
            ("complete_samples", 2),
            ("samples", [[2, 10, 0, 10, 1]]),
            ("samples", [[7, 8, 5, 12, 2]]),
            ("samples", [[7, 8, 5, 15, 2], [5, 9, 0, 12, 1]]),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                bad = copy.deepcopy(data)
                bad["groups"]["test/https"]["rows"][0][key] = value
                m.verify(bad)
        for key, value in [
            ("origin", "https://example.invalid"),
            ("fixture", []),
            ("summary", {}),
            ("rows", []),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                bad = copy.deepcopy(data)
                bad["groups"]["test/https"][key] = value
                m.verify(bad)

    def test_commands(self):
        paths = {"spider": "mock", "pool": "mockpool"}
        site = SimpleNamespace(url="http://127.0.0.1:8010", pages={})
        self.assertEqual(
            m.command(site, "rolling", paths), m.command(site, "window16", paths) + ["--rolling"]
        )
        site.url = "https://127.0.0.1:8010"
        wide = m.command(site, "window64", paths)
        self.assertEqual(wide[wide.index("--window") + 1], "64")
        self.assertEqual(wide[-2:], ["--https-pool", "mockpool"])
        early = m.command(site, "incremental", paths)
        self.assertEqual(early.count("--rolling"), 1)
        early.remove("--rolling")
        self.assertEqual(early, wide)
        self.assertEqual(m.command(site, "peer", paths)[-2:], [site.url, "4"])
        for bad in (0, 1, 5, 7, 10000):
            with self.assertRaises(ValueError):
                m.valid_rounds(bad)


if __name__ == "__main__":
    unittest.main()
