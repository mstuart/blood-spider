"""Synthetic cases only. No site sources, deployed pages or reader output."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reference import LIMIT, project


class Projection(unittest.TestCase):
    def test_only_top_level_explicit_slug(self):
        for value in ("safe-post", "'safe-post'", '"safe-post"  # route'):
            raw = f"\ufeff---\r\ntitle: Hidden\r\nmeta:\r\n  slug: nested\r\nslug: {value}\r\n---\r\nBody."
            self.assertEqual(project(raw.encode()), ("safe-post", "Body.", ""))
        for metadata in (
            "title: No slug",
            "parent:\n  slug: nested",
            "slug: a\nslug: b",
            "slug: [a, b]",
            "slug: !custom dynamic",
            "slug: *unknown",
            'slug: "unterminated',
            "slug: |\n  multiline",
        ):
            self.assertEqual(project(f"---\n{metadata}\n...\nBody".encode()), ("", "Body", ""))
        self.assertEqual(project(b"slug: in-body"), ("", "slug: in-body", ""))

    def test_document_order_and_boundaries(self):
        raw = """# Title
Paragraph with foo**bar**baz and [link *words*](https://example.org "ignored").
Next line.\\
Hard break.

- one
- two

> quoted `x.y`

| Table | Cells |
| --- | --- |
| red | [blue][target] |

[target]: /unseen

    a = 1
    b = 2

## Heading
~~~python
print('literal')
~~~
Last block."""
        self.assertEqual(
            project(raw.encode()),
            (
                "",
                (
                    "Title Paragraph with foobarbaz and link words. Next line. Hard break. one two "
                    "quoted x.y Table Cells red blue a = 1\nb = 2 Heading print('literal') Last block."
                ),
                "",
            ),
        )

    def test_comments_images_and_literal_syntax(self):
        raw = r"""<!--truncate-->
Lead<!-- raw {x} -->ing [**export**](https://example.org).
<!--
import a from 'm'
<Component />
-->**After**
![description](picture.png "caption")

Escaped \{value\} &lt;Panel&gt; &amp; 1 < 2.
"""
        self.assertEqual(
            project(raw.encode()), ("", "Leading export. After Escaped {value} <Panel> & 1 < 2.", "")
        )
        self.assertEqual(project(b"<!-- excerpt -->\n\n![alt](/image.jpg)"), ("", "", ""))

    def test_author_code_is_literal(self):
        raw = """Keep `{call()}` and `<Card />`.
```tsx {1,3}
import { V } from 'm';
export default <Widget title={V} />
<!-- preserve -->
```
    {{ value }}
"""
        self.assertEqual(
            project(raw.encode()),
            (
                "",
                (
                    "Keep {call()} and <Card />. import { V } from 'm';\nexport default <Widget title={V} />\n"
                    "<!-- preserve --> {{ value }}"
                ),
                "",
            ),
        )

    def test_reject_whole_file_without_returning_partial_text(self):
        cases = {
            "MDX import or export": [
                'import Thing from "./component.js"',
                'import "mod"',
                "export const a = 1",
                "Intro\nexport default 1",
                "export {x}",
                "> import * as x from 'x'",
            ],
            "MDX expression": ["hello {name}", "[x]({target})", "before {fn(\n1)} after"],
            "MDX component": ["<Widget/>", "inline <UI.Widget />", "<>fragment</>", "<Card prop={x} />"],
            "template directive": [
                "{{ name }}",
                "{% include 'a' %}",
                "<%= title %>",
                ":::note\nx\n:::",
                "[link](/posts/{{slug}})",
            ],
            "unsupported HTML": ["<div>raw</div>", "a <br /> b", "<!-- unclosed"],
        }
        for expected, examples in cases.items():
            for example in examples:
                with self.subTest(example=example):
                    source = f"---\nslug: route\n---\nBefore\n\n{example}\n\nAfter"
                    self.assertEqual(project(source.encode()), ("route", "", expected))

    def test_input_limits(self):
        self.assertEqual(project(b"x" * (LIMIT + 1)), ("", "", "oversized source"))
        self.assertEqual(project(b"x\xff"), ("", "", "invalid UTF-8"))
        self.assertEqual(project(b"---\nslug: broken"), ("", "", "unterminated front matter"))


if __name__ == "__main__":
    unittest.main()
