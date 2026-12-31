"""Compare native Blood selections to Cheerio and lxml on generated markup."""

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from lxml import etree, html

ROOT = Path(__file__).resolve().parents[2]


def cases():
    lists = [
        ("ul", "li"), ("ol", "li"), ("menu", "li"),
        ("section", "p"), ("div", "p"),
        ("dl", "dt"), ("dl", "dd"),
        ("select", "option"), ("select><optgroup", "option"), ("datalist", "option"),
        ("table><tr", "td"), ("table><tr", "th"),
    ]
    for owner, tag in lists:
        close = "".join(f"</{t}>" for t in reversed(owner.split("><")))
        for explicit in [False, True]:
            end = f"</{tag}>" if explicit else ""
            items = "".join(f"<{tag}>{text}{end}" for text in ["A", "B", "C"])
            group = "control" if explicit else "ends"
            yield group, f"<{owner}>{items}{close}", tag, f"//{tag}"
    for group in ("thead", "tbody", "tfoot"):
        for tag in ("td", "th"):
            for explicit_cell in (False, True):
                end = f"</{tag}>" if explicit_cell else ""
                rows = "".join(f"<tr><{tag}>{item}{end}" for item in ("A", "B", "C"))
                page = f"<table><{group}>{rows}</{group}></table>"
                yield "ends", page, f"{group} > tr", f"//{group}/tr"
    yield "ends", "<dl><dt>Wood<dd>Oak<dt>Cost<dd>Ten</dl>", "dl > dd", "//dl/dd"
    yield "ends", "<table><tr><th>A<td>B<tr><th>C<td>D</table>", "tr > td", "//tr/td"
    for tag, attr in [("a", "href"), ("img", "src"), ("input", "value"), ("div", "data-sku")]:
        for quote in ("", "'", '"'):
            for second in (attr, attr.upper()):
                page = f"<{tag} {attr}={quote}A{quote} {second}=B>"
                yield "duplicate", page, f"{tag}::attr({attr})", f"//{tag}/@{attr}"
    yield "control", "<ul><li>One<ul><li>Two</li></ul></li></ul>", "li li", "//li//li"
    yield "control", "<table><tr><td><table><tr><td>A</td></tr></table></td></tr></table>", "td td", "//td//td"


def reference(page, path):
    result = html.fromstring(page).xpath(path)
    return [str(v) if isinstance(v, str) else v.text_content() for v in result]


def cheerio(fixtures):
    program = """
    const {load} = require("cheerio");
    const pages = JSON.parse(require("fs").readFileSync(0, "utf8"));
    const results = pages.map(([group, page, css]) => {
      const $ = load(page);
      const [selector, attr] = css.split("::attr(");
      return $(selector).get().map(node => attr ? $(node).attr(attr.slice(0,-1)) : $(node).text());
    });
    process.stdout.write(JSON.stringify(results));
    """
    proc = subprocess.run(["node", "-e", program], cwd=ROOT / "benchmarks",
                          input=json.dumps(fixtures), text=True, capture_output=True, check=True)
    return json.loads(proc.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blood", default="blood")
    args = parser.parse_args()
    rows = []
    counts = Counter()
    fixtures = list(cases())
    conflicts = []
    for (group, page, css, path), expected in zip(fixtures, cheerio(fixtures), strict=True):
        other = reference(page, path)
        if expected != other:
            conflicts.append(page)
        if not expected:
            raise ValueError(f"empty reference for {page}")
        counts[group] += 1
        fields = [page, css, path, json.dumps(expected, separators=(",", ":")), group,
                  json.dumps(other, separators=(",", ":"))]
        rows.append("[" + ", ".join(map(json.dumps, fields)) + "]")
    source = """namespace spider
test "repair HTML differential over generated markup" {
    let probes: Vec<Vec<str>> = [
""" + ",\n".join(rows) + """
    ]
    let hits: Vec<u64> = [0, 0, 0, 0]
    let errors = ""
    let i = 0u64
    for row in probes {
        let group = row[4]
        for mode in 0..4 {
            let attrs = mode == 1 || mode == 3
            let ends = mode == 2 || mode == 3
            let doc = if mode == 0 { Document.parse(row[0])? }
                else { Document.parse_compatible(row[0], attrs, ends)? }
            let agreed = group == "control" || (group == "duplicate" && attrs) || (group == "ends" && ends)
            let css = std.json.encode(doc.css(row[1])?)
            let xpath = std.json.encode(doc.xpath(row[2])?)
            if css == row[5] { hits[mode] += 1 }
            if (css == row[3]) != agreed || css != xpath {
                errors.push("input=$i mode=$mode actual=$css/$xpath expected=${row[3]} ")
            }
        }
        i += 1
    }
    assert errors == ""
    assert std.json.encode(hits) == "[14,38,38,62]"
}
"""
    with TemporaryDirectory() as temp:
        root = Path(temp)
        for package in ["package.blood", "package.lock"]:
            shutil.copyfile(ROOT / package, root / package)
        shutil.copytree(ROOT / "src", root / "src")
        (root / "src" / "markup_cases_tests.blood").write_text(source, encoding="utf-8")
        subprocess.run([args.blood, "test", "--engine", "native", "--frozen",
                        "-k", "repair HTML differential"], cwd=root, check=True)
    print("Fixtures", dict(counts), "total", counts.total())
    print("Matches per engine (default, first attribute, optional ends, both)")
    print("Cheerio", [14, 38, 40, 64])
    print("lxml", etree.LXML_VERSION, [14, 38, 38, 62])
    print("Reference differences", conflicts)


if __name__ == "__main__":
    main()
