"""Checks for benchmark scoring. No binaries required."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import CASES, PARSER, encode_parentheses, score, structure


class RoundTrip(unittest.TestCase):
    def test_rendered_source(self):
        markdown = """# Install the package

See the [setup guide](/guide).

```bash
tool init --name demo
tool check
```

| Option | Default |
| --- | --- |
| name | demo |
"""
        labels, html = CASES["install"]
        target = structure(html, labels)
        self.assertEqual(structure(PARSER.render(markdown)), target)
        for old, new, field in [
            ("bash", "sh", "languages"),
            ("tool check", " tool check", "code"),
            ("# Install", "## Install", "headings"),
            ("/guide", "/other", "links"),
            ("name | demo", "demo | name", "tables"),
        ]:
            actual = structure(PARSER.render(markdown.replace(old, new)))
            self.assertEqual([key for key in target if actual[key] != target[key]], [field])
        doubled = structure(PARSER.render(markdown + "\n" + markdown))
        self.assertTrue(all(doubled[key] != target[key] for key in target))

    def test_order_is_significant(self):
        first = "~~~js\none\n~~~\n\n"
        second = "~~~sh\ntwo\n~~~\n\n"
        left = structure(PARSER.render(first + second))
        right = structure(PARSER.render(second + first))
        self.assertNotEqual(left["code"], right["code"])
        self.assertNotEqual(left["languages"], right["languages"])

    def test_markup_is_required(self):
        results = score({key: html for key, (_, html) in CASES.items()})
        self.assertEqual(set(results["passed"].values()), {0})
        with self.assertRaises(ValueError):
            score({})

    def test_exact_links_include_title_and_destination(self):
        left = structure(PARSER.render('[test](/fn(x) "ref")'))["links"]
        right = structure(PARSER.render('[test](/fn%28x%29 "ref")'))["links"]
        self.assertNotEqual(left, right)
        self.assertEqual(encode_parentheses(left), encode_parentheses(right))
        self.assertNotEqual(right, structure(PARSER.render('[test](/fn%28x%29)'))["links"])


if __name__ == "__main__":
    unittest.main()
