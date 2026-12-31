"""Compare cmark-rendered paragraphs and native query values on a local guide."""

import json
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

from cmarkgfm import github_flavored_markdown_to_html as render
from lxml import html
from markdownify import markdownify

cases = [
    ("<span>New </span><span>York</span>", "New York"),
    ("Save<strong> 25% </strong>today", "Save <strong>25%</strong> today"),
    ('Read<a href="/faq"> the FAQ </a>now.', 'Read <a href="/faq">the FAQ</a> now.'),
    ("<span>City</span><span> </span><em>Guide</em>", "City <em>Guide</em>"),
    ("The<span><strong> Red </strong></span>Door", "The <strong>Red</strong> Door"),
    ("<span>co</span><span>operate</span>", "cooperate"),
]


def paragraphs(md):
    return render(md).strip().splitlines()


with tempfile.TemporaryDirectory() as tmp:
    page, plan = Path(tmp, "guide.html"), Path(tmp, "plan.json")
    source = "".join("<p>" + s + "</p>" for s, _ in cases)
    page.write_text(source)

    def run(cmd, *args):
        return subprocess.check_output([sys.argv[1], cmd, page, *args], timeout=10, text=True)

    expected = ["<p>" + v + "</p>" for _, v in cases]
    spider = paragraphs(run("markdown"))
    competitor = paragraphs(markdownify(source))
    assert len(expected) == len(spider) == len(competitor)
    scores = {
        name: sum(x == y for x, y in zip(vals, expected))
        for name, vals in [("spider", spider), ("markdownify", competitor)]
    }
    controls = []
    for step in [{"xpath": "//p/a[starts-with(@href,'/')]/@href"}, {"css": "p > a::attr(href)"}]:
        plan.write_text(json.dumps({"steps": [step]}))
        controls.append(
            {
                "step": step,
                "spider": json.loads(run("query", "--query", plan))["values"],
                "lxml": html.fromstring(source).xpath(step.get("xpath", "//p/a/@href")),
            }
        )
    print(
        json.dumps(
            {
                "versions": {n: version(n) for n in ["cmarkgfm", "markdownify", "lxml"]},
                "expected": expected,
                "spider": spider,
                "markdownify": competitor,
                "scores": scores,
                "total": len(cases),
                "controls": controls,
            }
        )
    )
