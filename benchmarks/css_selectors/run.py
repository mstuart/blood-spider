"""Compare native CSS results against local Chromium on synthetic HTML."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTENT = [
    "", "<!--ad-->", " ", "\t", "\f", "\n", "\r\n", "&#32;", "&#x9;",
    "&nbsp;", " \n<!--ad-->\t", "<em></em>", "hello", "é", "&#8203;",
]
SELECTORS = [
    "span:empty", "span:EMPTY", "span:EmPtY", r"span:\65 mpty", r"span:empt\79",
    "span:not(:empty)", "span:empty + span", "span:has(+ :empty)",
    "span:empty ~ span", "span:empty + span:not(:empty)",
    "span:is(:empty, #key)", "span:where(:empty, #key)", "section:has(> span:empty)",
    "span:nth-child(2 of :empty)", "span:nth-last-child(1 of :not(:empty))",
    "span:empty, span#key", "*|span:empty", "span/* :empty */:empty",
    "[data-note=':empty']", '[data-note=":empty"]:empty',
    r".state\:empty", r".state\3A empty", r".state\:empty:empty",
    "template:empty", "img:empty",
]


def page(content):
    spans = "".join(
        f"""<span id='s{i}' class='state:empty' data-note=':empty'>{value}</span>"""
        for i, value in enumerate(content)
    )
    return (
        "<!doctype html><html><head></head><body>"
        f"<section id='mixed'>{spans}<span id='key'>Key</span></section>"
        "<section id='padded'><span id='only'> </span></section>"
        "<template id='slot'>text</template><img id='icon'></body></html>"
    )


PAGES = [page(CONTENT), page(CONTENT[::-1]), page(CONTENT[2:])]
ARTICLES = [
    "<article id='direct'><ul><li class='tag'>A</li><li>B</li></ul></article>",
    "<article id='nested'><ul></ul><div><ul><li class='tag'>C</li></ul></div></article>",
    "<article id='gap'><h2>Title</h2><p> </p></article>",
    "<article id='blank'><h2>Title</h2><p class='a>b' data-x='), > +'></p></article>",
]
RELATIVE_PAGES = [
    "<!doctype html><html><body>" + "".join(items) + "</body></html>"
    for items in (ARTICLES, ARTICLES[::-1], ARTICLES[::2] + ARTICLES[1::2])
]
RELATIVE_SELECTORS = [
    "article:has(> ul > li.tag)", "article:has(ul li.tag)", "article:has(>ul>li+li)",
    "article:has(~ article > p:empty)", "article:has(+ article > h2 + p:empty)",
    "article:has(+ article p:empty, > h2 ~ p:empty, > img)",
    "article:has(> h2 + p):has(+ article p)", "article:not(:has(> ul > li.tag, > div li))",
    "article:has(> :is(h1, h2) + p:nth-child(2 of h2, p):empty)",
    "article:HAS(h2 + p[data-x='), > +'])", r"article:\68 as(> h2 /* ) , > */ + .a\>b)",
    r"article:has(> \75 l  li)", "article:is(:has(h2 + p), :has(ul > li))",
    "article:nth-child(2 of :has(ul li))", "article:has(> ul)", "article:has(> h2)",
]

FORGIVING_SELECTORS = [
    "article:is(:has(> ul > li), #gap)", "article:where(#direct, :has(+ article > p:empty))",
    "article:is(:has(> ul > li), :unknown, #gap)",
    "article:where(:unknown, :has(+ article > h2 + p:empty), #direct)",
    "article:is(:has(> ul >), #gap)", "article:is(:has(> ul, :unknown), #blank)",
    "article:where(> ul, #nested, article::before)", "article:is(:unknown, :has(>))",
    "article:has(> :is(:unknown, ul) > li)", "article:has(> ul > :where(li.tag, :unknown))",
    "article:has(:is(:has(> li), p))", "article:has(:where(ul:has(li), h2))",
    "article:is(:has(> ul:has(li)), #gap)", "article:not(:is(:unknown, :has(ul > li)))",
    "article:nth-child(1 of :where(:unknown, :has(ul li), #blank))",
    r"article:\69 s(:unknown, :has(> p[data-x='), > +']), /* , ) */ #nested)",
    r"article:WHERE(:not(#direct, :unknown), :has(> p.a\>b))",
    "article:is(:unknown, :where(:has(> ul > li), :other), #gap):not(#nested)",
]

CLASS_SEPARATORS = [
    " ", "  ", "\t", "\r\n", "\f", "&#9;", "&#13;", "&#x20;",
    "\u00a0", "&nbsp;", "&#160;", "&#xA0;", "\u2003", "&emsp;", "\u202f", "\u200b",
]
CLASS_PAGES = [
    "<!doctype html><html><body>" + "".join(
        f"<a id='item{i}' class='nav{sep}item'></a>"
        for i, sep in enumerate(CLASS_SEPARATORS)
    ) + "</body></html>",
    """<!doctype html><html><body>
    <a id='one' class=' nav  item '></a><a id='two' class='nav&nbsp;item' class='nav item'></a>
    <a id='three' CLASS='nav&nbsp;item  x&region=GB'></a>
    <a id='four' class='nav item' class='nav&nbsp;item'></a><a id='five' class='nav'></a>
    <a id='six' class='nav\r\nitem'></a><a id='seven' class='nav&#13;item'></a>
    <a id='eight' class='nav&emsp;item'></a><a id='other'></a></body></html>""",
]
CLASS_SELECTORS = [
    ".nav", ".item", "a.nav.item", "a:not(.nav)", "[class~='nav']",
    "[class='nav item']", "[class='nav  item']", "[class=' nav  item ']",
    r"[class='nav\9 item']", r"[class='nav\a item']", r"[class='nav\d item']",
    ".nav\u00a0item", r".nav\a0 item", ".nav\u2003item", ".nav\u202fitem",
    "[class='nav\u00a0item  x&region=GB']", "[class='nav\u00a0item']", "[class]",
]

# The same attribute can be a list on one tag and a scalar on another.
LIST_PAIRS = [
    ("a", "rel"), ("a", "rev"), ("link", "rel"), ("link", "rev"), ("area", "rel"),
    ("th", "headers"), ("td", "headers"), ("form", "accept-charset"), ("iframe", "sandbox"),
    ("output", "for"), ("icon", "sizes"), ("object", "archive"), ("div", "accesskey"),
    ("div", "dropzone"), ("div", "data-k"), ("label", "for"),
]
LIST_SEPARATORS = [" ", "  ", "\n", "\t", "&#13;", "&nbsp;", "\u2003", "\u202f", "&#x200b;"]


def list_page():
    parts = ["<!doctype html><html><body>"]
    for tag, attr in LIST_PAIRS:
        for index, sep in enumerate(LIST_SEPARATORS):
            node = f'<{tag} id="{tag}-{attr}-{index}" {attr}="external{sep}NoFollow">'
            if tag not in {"link", "area"}:
                node += f"</{tag}>"
            if tag in {"th", "td"}:
                node = f"<table><tbody><tr>{node}</tr></tbody></table>"
            parts.append(node)
    parts.append('<a id="missing"></a><a id="empty" rel=""></a><a id="spaces" rel="  "></a>')
    parts.append('<a id="first" REL="external&nbsp;NoFollow" rel="external NoFollow"></a>')
    return "".join(parts) + "</body></html>"


LIST_SELECTORS = [
    f"{tag}[{attr}{test}]" for tag, attr in LIST_PAIRS for test in (
        '~="nofollow" i', '~="NoFollow"', '~="external"', '="external NoFollow"',
        '="external  NoFollow"', '="external\u00a0NoFollow"', r'="external\9 NoFollow"',
    )
] + [
    "a[rel]", "a[rel='']", "a[rel='  ']", "a[rel^='']", "a[rel$='']", "a[rel*='']",
    "a[rel~='']", "a[rel~=nofollow]", "a[rel]:not([rel~=nofollow])", "a[rel~=nofollow] + a",
]

ORACLE = """
const {chromium} = require('playwright');
(async () => {
  const [pages, selectors, executablePath] = JSON.parse(require('fs').readFileSync(0,'utf8'));
  const browser = await chromium.launch({executablePath: executablePath || undefined});
  try {
    const page = await browser.newPage({javaScriptEnabled: false, offline: true});
    const values = [];
    for (const html of pages) {
      await page.setContent(html);
      values.push(await page.evaluate(selectors => selectors.map(selector =>
        Array.from(document.querySelectorAll(selector), node => node.id)), selectors));
    }
    console.log(JSON.stringify({version: browser.version(), values}));
  } finally {
    await browser.close();
  }
})();
"""


def compare(binary, selectors, pages, oracle, flags):
    errors = []
    data = "".join(json.dumps(x) + "\n" for x in pages)
    for col, selector in enumerate(selectors):
        job = subprocess.run(
            [binary.resolve(), "batch", "css", selector + "::attr(id)", *flags],
            input=data, check=False, capture_output=True, text=True, timeout=10,
        )
        lines = job.stdout.splitlines()
        for row in range(len(pages)):
            expected = oracle[row][col]
            got = None
            if job.returncode == 0 and len(lines) == len(pages):
                got = json.loads(lines[row]).get("values")
            if got != expected:
                errors.append({"page": row, "css": selector, "expected": expected, "actual": got})
    total = len(selectors) * len(pages)
    return {
        "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "matches": total - len(errors), "total": total, "errors": errors,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--chromium", help="local Chromium executable (default Playwright)")
    args = parser.parse_args()
    report = {}
    failed = False
    for suite, pages, selectors, flags in [
        ("empty", PAGES, SELECTORS, []),
        ("relative", RELATIVE_PAGES, RELATIVE_SELECTORS, []),
        ("forgiving", RELATIVE_PAGES, FORGIVING_SELECTORS, []),
        ("class", CLASS_PAGES, CLASS_SELECTORS, ["--repair-html"]),
        ("lists", [list_page()], LIST_SELECTORS, ["--repair-html"]),
    ]:
        payload = json.dumps([pages, selectors, args.chromium])
        oracle = json.loads(subprocess.check_output(
            ["node", "-e", ORACLE], input=payload, text=True, timeout=40, cwd=ROOT / "docs",
        ))
        result = {"chromium": oracle["version"]}
        for name in ["before", "after"]:
            result[name] = compare(getattr(args, name), selectors, pages, oracle["values"], flags)
        failed |= bool(result["after"]["errors"])
        report[suite] = result
    print(json.dumps(report, indent=2))
    raise SystemExit(failed)


if __name__ == "__main__":
    main()
