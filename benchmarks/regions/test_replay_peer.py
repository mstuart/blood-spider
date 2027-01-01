"""Synthetic offline checks for the peer-only replay."""

import os
import sys
import unittest
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay_peer as peer

ROW = peer.ex.counts("a b c d".split(), "a b c d", "ok")
PAGES = [(str(i), "private", ["word"]) for i in range(10)]
PRIOR = {key: {"trafilatura": ROW} for key, _, _ in PAGES}


def drop_one(source, words):
    if source == "drop":
        os._exit(0)
    return ROW


class ReplayPeer(unittest.TestCase):
    def test_all_pages_including_tail(self):
        with patch.object(peer, "observe", drop_one):
            peer.replay(PAGES, PRIOR)
            wrong = {**PRIOR, "9": {"trafilatura": peer.ex.counts([], "", "empty")}}
            with self.assertRaisesRegex(ValueError, "changed"):
                peer.replay(PAGES, wrong)

    def test_worker_exits_successfully_without_a_result(self):
        with patch.object(peer, "observe", drop_one), self.assertRaises(BrokenProcessPool):
            peer.replay([*PAGES[:-1], ("9", "drop", [])], PRIOR)

    def test_serial_keeps_the_same_checks_without_an_outer_pool(self):
        with (
            patch.object(peer, "ProcessPoolExecutor", side_effect=AssertionError),
            patch.object(peer, "observe", return_value=ROW) as observe,
        ):
            peer.replay(PAGES, PRIOR, serial=True)
            self.assertEqual(observe.call_count, len(PAGES))
            for pages in (PAGES[::-1], PAGES[:-1], PAGES + PAGES[:1]):
                with self.assertRaises(ValueError):
                    peer.replay(pages, PRIOR, serial=True)
            observe.return_value = peer.ex.counts([], "", "error")
            with self.assertRaisesRegex(ValueError, "changed .*status.*ok to error") as error:
                peer.replay(PAGES, PRIOR, serial=True)
            self.assertNotIn("private", str(error.exception))

    def test_each_field_must_match(self):
        from concurrent.futures import Future

        for i, value in enumerate([5, 3, 0, "empty", peer.ex.digest("different")]):
            actual = ROW.copy()
            actual[i] = value
            result = Future()
            result.set_result(actual)
            with self.subTest(field=i), self.assertRaisesRegex(ValueError, "changed"):
                peer.check(ROW, result)

    def test_reject_wrong_order_and_missing_or_extra_pages(self):
        for pages in (PAGES[::-1], PAGES[:-1], PAGES + PAGES[:1]):
            with patch.object(peer, "observe", drop_one), self.assertRaises(ValueError):
                peer.replay(pages, PRIOR)

    def test_uses_frozen_peer(self):
        with (
            patch.object(peer, "reader", return_value=("extract", "md")),
            patch.object(peer.ex, "observe", return_value=ROW) as observe,
        ):
            self.assertEqual(peer.observe("private", ["word"]), ROW)
            name, paths, extract, path, words, md = observe.call_args.args
            self.assertEqual((name, paths, extract, words, md), ("trafilatura", {}, "extract", ["word"], "md"))
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
