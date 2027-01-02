"""Check timing records without reading a page or launching a worker."""

import sys
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import focus_timing as timing


class FocusTiming(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = timing.paired.load(timing.HERE / "focus_timing.json")
        cls.sources = timing.mixed.archive()

    def check(self, data, pins=timing.PINS):
        with redirect_stdout(StringIO()):
            timing.verify(data, self.sources, pins)

    def test_record(self):
        self.check(self.report)
        cards = timing.paired.load(timing.HERE / "card_timing.json")
        self.check(cards, timing.CARDS)
        with self.assertRaises(ValueError):
            self.check(cards)
        terms = timing.paired.load(timing.HERE / "term_timing.json")
        self.check(terms, timing.TERMS)
        with self.assertRaises(ValueError):
            self.check(terms, timing.CARDS)
        for name in ("supplement_timing.json", "supplement_repeat.json"):
            supplements = timing.paired.load(timing.HERE / name)
            self.check(supplements, timing.SUPPLEMENTS)
            with self.assertRaises(ValueError):
                self.check(supplements, timing.TERMS)
        for name in ("panel_timing.json", "panel_repeat.json", "panel_quiet.json"):
            panels = timing.paired.load(timing.HERE / name)
            self.check(panels, timing.PANELS)
            with self.assertRaises(ValueError):
                self.check(panels, timing.SUPPLEMENTS)

    def test_layout_record(self):
        layouts = timing.paired.load(timing.HERE / "layout_timing.json")
        self.check(layouts, timing.LAYOUTS)
        with self.assertRaises(ValueError):
            self.check(layouts, timing.PANELS)
        credits = timing.paired.load(timing.HERE / "credit_timing.json")
        self.check(credits, timing.CREDITS)
        with self.assertRaises(ValueError):
            self.check(credits, timing.LAYOUTS)

    def test_balanced_schedule(self):
        for pins in (timing.CARDS, timing.PINS, timing.TERMS, timing.SUPPLEMENTS,
                     timing.PANELS, timing.LAYOUTS, timing.CREDITS):
            orders = [order for _, order in timing.schedule((), pins)][1:]
            for column in zip(*orders):
                self.assertEqual([column.count(n) for n in pins], [4, 4, 4])

    def test_reject_changed_run(self):
        for field, value in enumerate(["previous", 0, True, "0" * 64]):
            with self.subTest(field=field), self.assertRaises(ValueError):
                data = deepcopy(self.report)
                data["groups"]["mixed_sites"][0][field] = value
                self.check(data)
        for change in ("drop", "double"):
            with self.subTest(change=change), self.assertRaises(ValueError):
                data = deepcopy(self.report)
                rows = data["groups"]["transfer"]
                if change == "drop":
                    rows.pop()
                else:
                    rows.append(rows[-1])
                self.check(data)


if __name__ == "__main__":
    unittest.main()
