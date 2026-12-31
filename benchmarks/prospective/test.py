"""Offline tests for the prospective protocol. No external corpus or readers."""

import gzip
import io
import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run


class ProspectiveTests(unittest.TestCase):
    def test_selection_is_offline(self):
        with patch.object(run.subprocess, "Popen", side_effect=AssertionError):
            sites = run.select()
        self.assertEqual((len(sites), len(set(sites.values()))), (295, 291))

    def test_full_commitment(self):
        # Simulate git cat-file --batch, including a changed last fixture.
        ref = {"main_content": "One one two three", "with": ["two three"], "without": ["spam"]}
        label = json.dumps({"ground_truth": ref}).encode()
        html = b"<p>One one two three</p>"
        sites = {"001": "same", "002": "same", "003": "other"}
        fixtures = {k: [d, run.digest(html), run.digest(label), run.digest(ref["main_content"].encode()),
                        4, 1, 1] for k, d in sites.items()}

        def blob(data):
            return f"oid blob {len(data)}\n".encode() + data + b"\n"

        for last in (html, html + b" "):
            stream = b"".join(blob(label) + blob(gzip.compress(raw)) for raw in (html, html, last))
            with patch.object(run, "RESERVE", run.commitment(fixtures)), patch.object(run.subprocess, "Popen") as git:
                proc = git.return_value.__enter__.return_value
                proc.wait.return_value = 0
                proc.stdout = io.BytesIO(stream)
                if last == html:
                    rows, pages = run.materialize("synthetic", sites)
                    self.assertEqual(rows, fixtures)
                    self.assertEqual(pages, [(k, ref, html) for k in sites])
                else:
                    with self.assertRaisesRegex(ValueError, "full WCXB reserve commitment"):
                        run.materialize("synthetic", sites)

    def test_scores_and_evidence(self):
        sites = {"1": "same", "2": "same", "3": "other"}
        fixtures = {k: [d, "", "", "", 4, 1, 1] for k, d in sites.items()}
        ref = {"main_content": "One one two three", "with": ["two three"], "without": ["spam"]}
        exact = run.wcxb.count(ref, ref["main_content"], "ok")
        partial = run.wcxb.count(ref, "ONE ONE ONE spam", "ok")
        empty = run.wcxb.count(ref, "", "abstain")
        error = run.wcxb.count(ref, "", "timeout")
        hashes = dict(candidate=run.digest(b"new"), previous=run.digest(b"old"))
        readers = {}
        for name, rows in (("candidate", [exact, empty, error]), ("previous", [empty] * 3),
                           ("trafilatura", [partial] * 3)):
            readers[name] = dict(version=run.VERSIONS[name], rows=rows, scores=run.summary(rows, fixtures))
            if name in hashes:
                readers[name]["sha256"] = hashes[name]
        scores = readers["candidate"]["scores"]
        self.assertEqual(scores["word"]["f1"], 1 / 3)
        self.assertEqual((scores["abstentions"], scores["errors"]), (1, 1))
        intervals = run.intervals(fixtures, readers)
        self.assertEqual(intervals["domains"], 2)
        self.assertEqual(intervals["word_f1_differences"]["trafilatura"],
                         dict(delta=round(-1 / 6, 8), low=-0.5, high=0.0))
        report = dict(fixtures=fixtures, wcxb=run.wcxb.REV, ids=list(sites), columns=run.wcxb.COLUMNS,
                      reference_tokens=[4] * 3, freeze_sha256=run.digest(b"synthetic"), python="3.12.0",
                      readers=readers, bootstrap=intervals)
        with patch.object(run, "RESERVE", run.commitment(fixtures)), patch.object(run, "FROZEN") as pin:
            pin.read_bytes.return_value = b"synthetic"
            run.verify(report, sites, hashes)
            for corrupt in (lambda r: r["ids"].reverse(),
                            lambda r: r["fixtures"]["2"].__setitem__(4, 5),
                            lambda r: r["readers"]["previous"].update(sha256=hashes["candidate"]),
                            lambda r: r["readers"]["candidate"]["rows"].pop(),
                            lambda r: r["readers"]["candidate"]["rows"][0].__setitem__(-2, "abstain"),
                            lambda r: r["readers"]["candidate"]["scores"]["word"].update(f1=1),
                            lambda r: r["bootstrap"].update(domains=3)):
                changed = deepcopy(report)
                corrupt(changed)
                with self.assertRaises(ValueError):
                    run.verify(changed, sites, hashes)


if __name__ == "__main__":
    unittest.main()
