"""Offline tests. Parser integration is optional for stdlib-only runs."""

import json
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run


class NumberedCode(unittest.TestCase):
    def setUp(self):
        self.pages = run.fixtures()

    def test_sources(self):
        preview = self.pages["preview"]
        self.assertIn("&lt;", preview.html)
        self.assertIn("&amp;", preview.html)
        self.assertTrue(preview.code.endswith('yield "a & b"  \n\n'))
        self.assertEqual(preview.html.count("<td>"), preview.code.count("\n"))
        self.assertIn("<span", self.pages["highlighted"].html)
        self.assertEqual(self.pages["highlighted"].code, self.pages["article"].code)
        menu = self.pages["article"].html.replace("<table", "<nav><table").replace("</table>", "</table></nav>")
        self.assertEqual(menu, self.pages["menu"].html)

    def test_independent_scores(self):
        case = self.pages["preview"]
        good = dict(status="ok", markdown="sample", blocks=[case.code], text=case.text)
        self.assertTrue(run.score(case, good, True)["passed"])
        for blocks in ([], [case.code.rstrip() + "\n"], [case.code.expandtabs()],
                       [case.code.replace("  \n", "\n")], [case.code, case.code]):
            result = run.score(case, {**good, "blocks": blocks}, True)
            self.assertTrue(result["ordered_words"])
            self.assertFalse(result["exact_code"] or result["passed"])
        for text in (case.text + " Line 1", " ".join(reversed(case.text.split()))):
            result = run.score(case, {**good, "text": text}, True)
            self.assertTrue(result["exact_code"])
            self.assertFalse(result["ordered_words"] or result["passed"])

    def test_controls(self):
        for name in ("menu", "buttons"):
            case = self.pages[name]
            clean = dict(status="ok", markdown=case.text, blocks=[], text=case.text)
            self.assertIsNone(run.score(case, clean, False)["exact_code"])
            self.assertTrue(run.score(case, clean, False)["passed"])
            for change in (dict(blocks=[""]), dict(text=case.text + " 2"),
                           dict(status="empty", markdown="", text="")):
                self.assertFalse(run.score(case, {**clean, **change}, False)["passed"])

    @unittest.skipUnless(find_spec("markdown_it") and find_spec("lxml"), "optional Markdown parser")
    def test_parse(self):
        parser = run.engine()

        def score(case, body):
            md = f"{run.LEAD}\n\n{body}\n\n{run.TAIL}"
            return run.score(case, run.parse(md, "ok", parser), True)

        case = self.pages["literal_fence"]
        self.assertTrue(score(case, f"`````\n{case.code}`````")["passed"])
        self.assertFalse(score(case, f"```\n{case.code}```")["exact_code"])
        case = self.pages["article"]
        indented = "\n".join("    " + line for line in case.code.splitlines())
        self.assertTrue(score(case, indented)["passed"])
        collapsed = case.code.replace("\n\n", "\n")
        self.assertFalse(score(case, f"```\n{collapsed}```")["passed"])

    def test_report(self):
        case = self.pages["preview"]
        pages = {"preview": case}
        build = dict(version="spider 0.0.0", sha256="f" * 64, exit=1)
        builds = dict(before=build, after=build)
        evidence = {"preview": {reader: dict(status="empty", markdown="", blocks=[], text="")
                                for reader in run.READERS}}
        saved = run.report(pages, builds, evidence)
        with TemporaryDirectory(dir=run.HERE) as tmp:
            path = Path(tmp) / "result.json"
            path.write_text(json.dumps(saved))
            self.assertEqual(run.verify(path, pages), saved)
            saved["scores"]["preview"]["after"]["passed"] = True
            path.write_text(json.dumps(saved))
            with self.assertRaisesRegex(ValueError, "report changed"):
                run.verify(path, pages)
        entry = evidence["preview"]["trafilatura"]
        for change in (dict(status="error"), dict(markdown="leak"), dict(blocks=["leak"]),
                       dict(text="leak"), dict(blocks=None)):
            evidence["preview"]["trafilatura"] = {**entry, **change}
            with self.assertRaises(ValueError):
                run.report(pages, builds, evidence)


if __name__ == "__main__":
    unittest.main()
