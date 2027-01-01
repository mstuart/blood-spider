"""Synthetic tests only. No reader, corpus or network access."""

import json
import sys
import unittest
from copy import deepcopy
from html.parser import HTMLParser
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run
from fixtures import MENU, PANEL, STORIES, block


class Reference(HTMLParser):
    """Cross-check hand-authored sequences against the generated HTML in tests."""

    def __init__(self):
        super().__init__()
        self.words, self.links, self.skip = [], [], None

    def handle_starttag(self, tag, attrs):
        if self.skip:
            return
        if tag in ("head", "header", "aside") or (tag == "th" and dict(attrs).keys() & {"id", "class"}):
            self.skip = tag
        elif tag == "a":
            self.links.append(["", dict(attrs)["href"]])

    def handle_endtag(self, tag):
        if tag == self.skip:
            self.skip = None

    def handle_data(self, data):
        if not self.skip:
            self.words.extend(run.tokens(data))
            if self.links and not self.links[-1][0]:
                self.links[-1][0] = data


class Placement(unittest.TestCase):
    pages = run.fixtures()

    def test_pairs(self):
        self.assertEqual(len({p.html for p in self.pages.values()}), 48)
        for name, case in self.pages.items():
            markup = block(case.kind)[2]
            ref = Reference()
            ref.feed(case.html)
            self.assertEqual(ref.words, case.words)
            self.assertEqual(ref.links, case.links if case.placement == "body" else [])
            self.assertEqual(case.html.count('href="/'), 3 if name.endswith("light") else 24)
            surrounding = " ".join((*STORIES[case.kind], *MENU, "Related content Line 1 2 3 4 5"))
            self.assertTrue(set(case.target).isdisjoint(run.tokens(surrounding)))
            if case.placement == "body":
                panel = self.pages[name.replace("_body_", "_related_")]
                self.assertEqual(case.html.replace(markup, PANEL.format(markup)), panel.html)
                self.assertEqual(len(case.words), len(panel.words) + len(case.target))

    def test_scores(self):
        for kind in STORIES:
            case = self.pages[f"article_{kind}_body_light"]
            panel = self.pages[f"article_{kind}_related_light"]

            def score(words, links=(), page=case):
                return run.score(page, dict(text=" ".join(words), links=links))

            good = score(case.words, case.links)
            self.assertTrue(good["retained"] and good["exact_block"] and good["ordered_article"])
            self.assertEqual(good["links"], len(case.links))
            self.assertEqual(score(case.words)["links"], 0)
            if case.links:
                wrong = [[case.links[0][0], case.links[1][1]]]
                self.assertEqual(score(case.words, wrong)["links"], 0)
                self.assertTrue(score(panel.words, wrong, panel)["false_inclusion"])
            i = case.words.index(case.target[0])
            words = case.words.copy()
            words[i], words[i + 1] = words[i + 1], words[i]
            swapped = score(words)
            self.assertEqual(swapped["word_f1"], 1)
            self.assertTrue(swapped["retained"])
            self.assertFalse(swapped["exact_block"] or swapped["ordered_article"])
            self.assertFalse(score(case.words + case.target)["exact_block"])
            self.assertFalse(score(case.words[:i] + case.words[i + 1:])["retained"])
            self.assertTrue(score(panel.words, page=panel)["clean"])
            self.assertTrue(score(panel.words + case.target[:1], page=panel)["false_inclusion"])
            self.assertFalse(score([], page=panel)["clean"])
            self.assertFalse(any(score([]).values()))

    @unittest.skipUnless(find_spec("markdown_it") and find_spec("lxml"), "optional Markdown parser")
    def test_parse(self):
        parser = run.engine()
        case = self.pages["main_list_body_light"]
        md = "\n".join(f"- [{label}]({url})" for label, url in case.links)
        parsed = run.parse(md, parser)
        self.assertEqual(parsed["links"], case.links)
        self.assertEqual(run.tokens(parsed["text"]), case.target)
        self.assertFalse(run.tokens(run.parse("", parser)["text"]))

    def test_report(self):
        build = dict(version="spider 0.0.0", sha256="a" * 64, exit=0)
        replies, outputs = {}, {}
        for name, case in self.pages.items():
            text = " ".join(case.words)
            links = case.links if case.placement == "body" else []
            md = text
            for label, url in links:
                md = md.replace(label.lower(), f"[{label}]({url})")
            key = run.digest(md)
            outputs[key] = dict(markdown=md, text=text, links=links)
            replies[name] = {r: dict(status="ok", markdown_sha256=key) for r in run.READERS}
        saved = run.report(self.pages, dict(before=build, spider=build), replies, outputs)
        total = saved["summary"]["spider"]["all"]
        self.assertEqual((total["covered"], total["ordered_article"], total["mean_word_f1"]), (48, 48, 1))
        self.assertEqual((total["retained"], total["exact_block"], total["links"]), (24, 24, 72))
        self.assertEqual((total["clean"], total["false_inclusion"], total["false_links"]), (24, 0, 0))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.json"
            path.write_text(json.dumps(saved))
            self.assertEqual(run.verify(path, self.pages), saved)
            page, key = next(iter(replies)), next(iter(outputs))
            for fields, value in [
                (("expected", page, "gold_sha256"), "0" * 64), (("source_sha256", run.SOURCES[0]), "f" * 64),
                (("summary", "spider", "all", "links"), 71), (("scores", page, "spider", "covered"), 1),
                (("replies", page, "before", "status"), "empty"), (("outputs", key, "markdown"), "tampered"),
                (("outputs", key, "text"), ""), (("outputs", key, "links"), []), (("builds", "before", "exit"), 1),
            ]:
                changed = deepcopy(saved)
                node = changed
                for field in fields[:-1]:
                    node = node[field]
                node[fields[-1]] = value
                del changed["report_sha256"]
                changed["report_sha256"] = run.digest(run.canonical(changed))
                path.write_text(json.dumps(changed))
                with self.subTest(fields=fields), self.assertRaises(ValueError):
                    run.verify(path, self.pages)
            path.write_text('{"protocol":1,' + json.dumps(saved)[1:])
            with self.assertRaisesRegex(ValueError, "duplicate"):
                run.verify(path, self.pages)


if __name__ == "__main__":
    unittest.main()
