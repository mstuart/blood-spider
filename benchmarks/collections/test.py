"""Offline negative tests for the collection comparison. No corpus or executable required."""

import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ref = dict(main_content="One one two three", **{"with": ["two three"], "without": ["spam"]})
        exact = run.wcxb.count(ref, ref["main_content"], "ok")
        partial = run.wcxb.count(ref, "ONE ONE ONE spam", "ok")
        abstention = run.wcxb.count(ref, "", "abstain")
        error = run.wcxb.count(ref, "", "exit 2")
        pages = {
            "1": ["listing", "same", "", "", "", 4, 4, 1, 1],
            "2": ["collection", "same", "", "", "", 4, 4, 1, 1],
            "3": ["collection", "other", "", "", "", 4, 4, 1, 1],
        }
        readers = dict(collection=[exact, abstention, error], article=[abstention, abstention, error],
                       trafilatura=[partial, partial, partial])
        cls.data = {name: dict(rows=pages) for name in run.GROUPS}
        cls.report = dict(wcxb=run.wcxb.REV, manifest=run.PIN, columns=run.wcxb.COLUMNS,
                          python="3.12.0", trafilatura=run.PEER,
                          spider=dict(version=run.VERSION, sha256=run.digest(b"synthetic")))
        stats = run.summarize(pages, readers)
        for name in run.GROUPS:
            cls.report[name] = copy.deepcopy(dict(ids=list(pages), readers=readers,
                                                input_sha256=[run.digest(k.encode()) for k in pages],
                                                **stats))

    def test_denominators(self):
        run.verify(self.data, self.report, False)
        group = self.report["evaluation"]
        scores = group["scores"]["all"]["collection"]
        self.assertEqual(scores["word"], dict(precision=1 / 3, recall=1 / 3, f1=1 / 3))
        self.assertEqual((scores["empty"], scores["abstentions"], scores["errors"]), (2, 1, 1))
        self.assertEqual(scores["with_rate"], 1 / 3)
        self.assertEqual(group["scores"]["collection"]["collection"]["word"]["f1"], 0)
        self.assertEqual(group["scores"]["all"]["trafilatura"]["without_rate"], 1)
        # The exact match and abstention share one site. Sampling either domain twice
        # produces an upper difference of zero or a lower difference of minus one half.
        self.assertEqual(group["bootstrap"]["domains"], 2)
        self.assertEqual(group["bootstrap"]["collection_minus"]["trafilatura"],
                         dict(delta=round(-1 / 6, 8), low=-0.5, high=0.0))

    def test_reject_false_claims(self):
        for name, corrupt in (
            ("wrong order", lambda r: r["ids"].reverse()),
            ("missing page", lambda r: r["ids"].pop()),
            ("missing reader", lambda r: r["readers"].pop("article")),
            ("missing row", lambda r: r["readers"]["collection"].pop()),
            ("extra row", lambda r: r["readers"]["trafilatura"].append([0])),
            ("wrong input count", lambda r: r["input_sha256"].pop()),
            ("wrong reference size", lambda r: r["readers"]["collection"][0].__setitem__(2, 1)),
            ("false success", lambda r: r["readers"]["collection"][1].__setitem__(-2, "ok")),
            ("hidden output", lambda r: r["readers"]["collection"][0].__setitem__(-2, "abstain")),
            ("false snippet", lambda r: r["readers"]["article"][0].__setitem__(7, 2)),
            ("missed error", lambda r: r["scores"]["all"]["collection"].update(errors=0)),
            ("missing failures", lambda r: r["scores"]["all"]["collection"]["word"].update(f1=1.0)),
            ("wrong domain count", lambda r: r["bootstrap"].update(domains=3)),
            ("false interval", lambda r: r["bootstrap"]["collection_minus"]["trafilatura"].update(low=0)),
        ):
            with self.subTest(name=name):
                changed = copy.deepcopy(self.report)
                corrupt(changed["development"])
                with self.assertRaises(ValueError):
                    run.verify(self.data, changed, False)

    def test_identity(self):
        with patch.object(run, "frozen", return_value=dict(version=run.VERSION, sha256=run.digest(b"other"))):
            with self.assertRaisesRegex(ValueError, "wrong binary"):
                run.verify(self.data, self.report, True)
        with self.assertRaisesRegex(ValueError, "settings changed"):
            run.verify(self.data, dict(self.report, trafilatura="0.0.0"), False)
        with self.assertRaisesRegex(ValueError, "unexpected inputs"):
            run.verify(self.data, dict(self.report, manifest="other"), False)

    def test_pinned_split(self):
        sample = run.manifest()
        self.assertEqual([len(sample[name]["rows"]) for name in run.GROUPS], [72, 90])


if __name__ == "__main__":
    unittest.main()
