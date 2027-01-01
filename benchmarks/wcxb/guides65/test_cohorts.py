import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cohorts as c


def row(text):
    return c.score.count({"main_content": "one two three four", "with": ["one"], "without": []},
                         text, "ok" if text else "abstain")


def group(ids):
    exact, skipped = row("one two three four"), row("")
    return {key: [site, 1, 0] for key, site in ids}, dict(
        spider=[exact] * len(ids), previous=[skipped] * len(ids), trafilatura=[exact] * len(ids))


class Groups(unittest.TestCase):
    def test_four_token_page_mean_counts_abstentions_and_repetitions(self):
        self.assertEqual(c.four_per_page([row("one two three four"), row("")]), 0.5)
        self.assertEqual(c.four_per_page([[10, 0, 0, 2, 1, 3], [10, 0, 0, 0, 0, 4]]), 0.25)
        pages, readers = group([("a", "a.test"), ("b", "b.test")])
        readers["spider"][1] = row("")
        self.assertNotIn("mean_page_four_f1", c.compare(pages, readers))
        report = c.compare(pages, readers, page_scores=True)
        self.assertEqual(report["mean_page_four_f1"], dict(spider=0.5, previous=0, trafilatura=1))


    def test_pooled_scores_weight_each_article_and_keep_abstentions(self):
        first = group([("a", "x"), ("b", "x")])
        more = group([("c", "y")])
        more[1]["spider"] = [row("")]
        report = c.combine(dict(first=first, more=more))["pooled"]
        self.assertEqual(report["domains"], 2)
        self.assertAlmostEqual(report["scores"]["spider"]["word"]["f1"], 2/3)
        self.assertEqual(report["scores"]["spider"]["empty"], 1)
        self.assertEqual(report["word_f1_by_page"]["trafilatura"], dict(win=0, tie=2, loss=1))

    def test_no_overlap(self):
        first = group([("a", "x")])
        for key, site in (("a", "y"), ("b", "x")):
            with self.assertRaisesRegex(ValueError, "across groups"):
                c.combine(dict(first=first, duplicate=group([(key, site)])))

    def test_reference_or_count_mismatch(self):
        ids, data = group([("a", "x")])
        data["trafilatura"][0][2] += 1
        with self.assertRaisesRegex(ValueError, "different references"):
            c.compare(ids, data)
        data["trafilatura"] = []
        with self.assertRaisesRegex(ValueError, "missing article"):
            c.compare(ids, data)


if __name__ == "__main__":
    unittest.main()
