"""Check the workload and the saved-report verifier without starting Spider."""

from copy import deepcopy
from itertools import permutations
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, call

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run


class WorkloadTest(unittest.TestCase):
    def test_every_position_and_predecessor_is_balanced(self):
        for position in zip(*run.ORDERS, strict=True):
            self.assertCountEqual(position, run.METHODS)
        adjacent = [pair for order in run.ORDERS for pair in zip(order, order[1:])]
        self.assertCountEqual(adjacent, permutations(run.METHODS, 2))

    def test_identical_inputs_and_exact_call_shapes(self):
        pages, groups, _, _ = run.design(False)
        self.assertEqual([page for group in groups for page in group], pages)
        self.assertEqual([len(group) for group in groups], [8] * 8)
        client = MagicMock()
        run.convert(client, "single", pages, groups)
        self.assertEqual(client.markdown.call_args_list, [call(p, main=True) for p in pages])
        run.convert(client, "batch", pages, groups)
        client.markdown_many.assert_called_once_with(pages, main=True)
        client.reset_mock()
        run.convert(client, "fresh_micro", pages, groups)
        self.assertEqual(client.markdown_many.call_args_list, [call(g, main=True) for g in groups])
        run.convert(client, "session_micro", pages, groups)
        client.markdown_session.assert_called_once_with(main=True)
        context = client.markdown_session.return_value
        calls = context.__enter__.return_value.markdown_many.call_args_list
        self.assertEqual(calls, [call(g) for g in groups])
        context.__exit__.assert_called_once_with(None, None, None)


class ReportTest(unittest.TestCase):
    def setUp(self):
        _, _, answers, orders = run.design(True)
        # Paired median = 0.75, unlike the ratio of medians = 0.625.
        rows = []
        for order, session, fresh in zip(orders, [1, 2, 3, 8], [1, 2, 6, 32], strict=True):
            rows.append([[name, session if name == "session_micro" else fresh, run.digest(answers)]
                         for name in order])
        env = dict(python="3.12", spider="spider 1.2.3", binary_sha256="b" * 64, client_sha256="c" * 64)
        self.data = run.report(rows, env, True)

    def test_verify_roundtrip_and_matched_ratios(self):
        saved = json.loads(json.dumps(self.data), object_pairs_hook=run.unique)
        run.verify(saved, True)
        self.assertEqual(saved["total_pages"], 128)
        self.assertEqual(saved["median_wall_ns"]["session_micro"], 2.5)
        self.assertEqual(saved["paired_session_over"]["fresh_micro"],
                         {"median": 0.75, "session_faster": 2})
        with self.assertRaises(ValueError):
            run.verify(saved, False)

    def test_reject_changes(self):
        for path, change in [
            (["total_pages"], 129),
            (["inputs_sha256"], "0" * 64),
            (["outputs_sha256"], "0" * 64),
            (["environment", "client_sha256"], "abc"),
            (["rows", 0, 0, 0], "batch"),
            (["rows", 1, 1, 1], True),
            (["rows", 2, 0, 1], -1),
            (["rows", 3, 0, 2], "0" * 64),
            (["rows", 3], []),
            (["median_wall_ns", "batch"], 11),
            (["paired_session_over", "single", "median"], 1.1),
        ]:
            data = deepcopy(self.data)
            item = data
            for key in path[:-1]:
                item = item[key]
            item[path[-1]] = change
            with self.subTest(path=path), self.assertRaises(ValueError):
                run.verify(data, True)
        with self.assertRaises(ValueError):
            json.loads('{"rows":[],"rows":[]}', object_pairs_hook=run.unique)


if __name__ == "__main__":
    unittest.main()
