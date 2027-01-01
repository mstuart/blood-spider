"""Check the technical evaluator without a corpus, browser or installed readers."""

import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from technical import compare as c, prepare


class Evaluation(unittest.TestCase):
    def setUp(self):
        words = " ".join(f"word{i}" for i in range(48))
        identifier = c.digest("sample")
        self.plan = {"spec": {"order": [identifier]}}
        self.data = {"retained": {identifier: ["site", None, None, c.digest(words), None, 48]}}
        scores = c.score.score_page(words, {k: ("ok", words) for k in c.score.READERS})
        rows = [dict(id=identifier, site="site", scores=scores)]
        self.report = dict(rows=rows, freeze=c.history.commitment(self.plan), summary=c.score.summarize(rows))

    def test_inventory_limits_paths_and_modes(self):
        sha = "1" * 40
        data = (f"100644 blob {sha}    21\tsrc/content/notes/a.mdx\0"
                f"100644 blob {sha}    21\tsrc/content/notes/sub/b.mdx\0"
                f"120000 blob {sha}    21\tsrc/content/notes/link.mdx\0").encode()
        self.assertEqual(prepare.inventory(data, prepare.SOURCE[1]), {"src/content/notes/a.mdx": [sha, 21]})
        with self.assertRaises(ValueError):
            prepare.inventory(data * 2, prepare.SOURCE[1])

    def test_verified_membership_and_scores(self):
        c.verify(self.report, self.plan, self.data)
        for path in ("freeze", "rows.0.id", "rows.0.site", "rows.0.scores.reference_sha256",
                     "rows.0.scores.words", "summary.site_mean.count"):
            saved = copy.deepcopy(self.report)
            obj = saved
            *parts, key = path.split(".")
            for part in parts:
                obj = obj[int(part)] if part.isdigit() else obj[part]
            obj[key] = "changed"
            with self.assertRaises(ValueError):
                c.verify(obj, self.plan, self.data)

    def test_missing_and_extra_results(self):
        for rows in ([], self.report["rows"] * 2):
            with self.assertRaises(ValueError):
                c.verify({**self.report, "rows": rows}, self.plan, self.data)

    def test_selection_checks_deployment_and_source_routes(self):
        data, order = c.select()
        self.assertEqual(len(order), 13)
        for index in (1, 2):
            changed = copy.deepcopy(data)
            changed["paths"][order[0]][index] = "unpaired"
            original = c.history.load

            def load(raw):
                content = original(raw)
                return changed if isinstance(content, dict) and "paths" in content else content

            with patch.object(c.history, "load", side_effect=load), self.assertRaises(ValueError):
                c.select()


if __name__ == "__main__":
    unittest.main()
