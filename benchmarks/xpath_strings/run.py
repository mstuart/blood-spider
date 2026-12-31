"""Check native CSS and XPath on synthetic labels against Chromium and lxml."""

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path

from lxml import etree, html

ROOT = Path(__file__).resolve().parents[2]
LABELS = [
    '<a id="left" class="price" href="/x">\n   Buy <b>now</b>\n</a>',
    '<a id="space" class="price sale" href="/y">Buy&nbsp;now</a>',
    '<a id="join" title=" Buy&#9; now ">Bu<b>y</b> now</a>',
    '<a id="right"><span>Buy</span> now</a>',
    '<a id="icon"><svg></svg></a>',
    '<a id="comment">Buy<!-- x --> now</a>',
    '<a id="later">Try <img>Buy now</a>',
    '<a id="off">Wait</a>',
]
PAGES = [
    "<!doctype html><html><body><section>" + "\n".join(labels) + "</section></body></html>"
    for labels in [LABELS, LABELS[::-1], LABELS[1::2]]
]
CSS = [
    "section > a:first-child",
    "a:has(> b)",
    "a:not([href])",
    "a:empty",
    "a[href$='y']",
    "a[class~='sale']",
    "a:has(+ a[title])",
    "a:is(.price, #join)",
    "a:nth-child(2n+1 of a[href])",
]
XPATH = [
    "//a[text()=' now']",
    "//a[contains(text(), 'Buy')]",
    "//a[.='Buy now']",
    "//a[contains(.,'Buy now')]",
    "//a[starts-with(.,'Buy')]",
    "//a[normalize-space(.)='Buy now']",
    "//a[normalize-space()='Buy now']",
    "//a[normalize-space(text())='Buy']",
    "//a[contains(normalize-space(.), 'Buy now')]",
    "//a[not(normalize-space(.))]",
    "//a[normalize-space(@title)='Buy now']",
    "//a[normalize-space(.)='Buy now'][last()]",
]
CHROMIUM = """
const { chromium } = require("playwright-core");
(async () => {
  const [pages, selectors, executablePath] = JSON.parse(require("fs").readFileSync(0, "utf8"));
  const browser = await chromium.launch({executablePath, chromiumSandbox:true});
  try {
    const page = await browser.newPage({offline:true, javaScriptEnabled:false});
    const results = [];
    for (const source of pages) {
      await page.setContent(source);
      results.push(await page.evaluate(({css,xpath}) => {
        const ids = {};
        for (const s of css) ids[s] = Array.from(document.querySelectorAll(s), n => n.id);
        for (const s of xpath) {
          const found = document.evaluate(s,document,null,XPathResult.ORDERED_NODE_SNAPSHOT_TYPE,null);
          ids[s] = Array.from({length:found.snapshotLength}, (_,i) => found.snapshotItem(i).id);
        }
        return ids;
      }, selectors));
    }
    console.log(JSON.stringify([browser.version(), results]));
  } finally { await browser.close(); }
})();
"""


def check(binary, expected):
    frames = "".join(json.dumps(page) + "\n" for page in PAGES)
    counts = Counter()
    for kind, selectors, suffix in [("css", CSS, "::attr(id)"), ("xpath", XPATH, "/@id")]:
        for selector in selectors:
            run = subprocess.run(
                [binary, "batch", kind, selector + suffix],
                input=frames,
                check=False,
                text=True,
                capture_output=True,
                timeout=15,
            )
            if run.returncode == 2 and not run.stdout:
                counts[kind + "_rejected"] += len(PAGES)
                continue
            run.check_returncode()
            values = [json.loads(line) for line in run.stdout.splitlines()]
            reference = [{"ok": True, "values": row[selector]} for row in expected]
            if values != reference:
                raise ValueError((selector, values, reference))
            counts[kind + "_matched"] += len(PAGES)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--before", type=Path)
    parser.add_argument("--chromium", required=True)
    args = parser.parse_args()
    source = json.dumps([PAGES, {"css": CSS, "xpath": XPATH}, args.chromium])
    version, expected = json.loads(
        subprocess.check_output(
            ["node", "-e", CHROMIUM], input=source, text=True, cwd=ROOT / "renderer", timeout=30
        )
    )
    print("Chromium", version, "lxml", etree.LXML_VERSION)
    for page, row in zip(PAGES, expected, strict=True):
        root = html.fromstring(page)
        for selector in XPATH:
            if row[selector] != root.xpath(selector + "/@id"):
                raise ValueError(f"reference engines disagree on {selector}")
    if args.before:
        print("Before", dict(check(args.before.resolve(strict=True), expected)))
    counts = check(args.binary.resolve(strict=True), expected)
    print("Candidate", dict(counts))
    if counts["xpath_rejected"] or counts["css_rejected"]:
        raise SystemExit("candidate rejected a selector")


if __name__ == "__main__":
    main()
