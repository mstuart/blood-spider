"""Exercise opt-in parsing and legacy behavior on local synthetic pages."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

BINARY = Path(sys.argv[1]).resolve(strict=True)
REPAIR = "--repair-html"
GROUPS = "<select><option>All<optgroup label=A><option>Oak<option>Pine<optgroup label=B><option>Ash</select>"
SHOP = '<head><title>Shop</title><body><a href="/buy">Buy</a></body>'
FARES = ("<table><colgroup id=item><col><colgroup id=price><col><thead><tr><th>Route<th>Fare"
         "<tbody><tr><td>Bus<td>21<tr><td>Rail<td>25<tfoot><tr><td>Total<td>46</table>")
CASES = [
    (f"<!doctype html><html>{SHOP}</html>", "html > body a::attr(href)", "//html/body//a/@href", [], ["/buy"]),
    (SHOP, "head a::attr(href)", "//head//a/@href", ["/buy"], []),
    (SHOP, "head", "//head", ["Shop Buy"], ["Shop"]),
    (FARES, "table > colgroup::attr(id)", "//table/colgroup/@id", ["item"], ["item", "price"]),
    (FARES, "table > tbody > tr > td:last-child", "//table/tbody/tr/td[last()]", [], ["21", "25"]),
    ("<table><colgroup><col><tr><td>Local</table>", "table > tr > td", "//table/tr/td", [], ["Local"]),
    ("<ul><li><p>A<li><p>B</ul>", "ul > li", "//ul/li", ["A B"], ["A", "B"]),
    ("<table><tbody><tr><td><p>Item<td><p>15<tr><td><p>Bar<td><p>17</table>",
     "tbody > tr > td:nth-child(2)", "//tbody/tr/td[2]", [], ["15", "17"]),
    ('<textarea><a href="/fake">Buy &amp; sell</a></textarea><a href="/real">Read</a>',
     "a::attr(href)", "//a/@href", ["/fake", "/real"], ["/real"]),
    (GROUPS, "option", "//option", ["All Oak Pine Ash", "Oak Pine Ash", "Pine Ash", "Ash"],
     ["All", "Oak", "Pine", "Ash"]),
    ("<ol><li>A<li>B</ol>", "li", "//li", ["A B", "B"], ["A", "B"]),
    ("<p>One<p>Two", "p", "//p", ["One Two", "Two"], ["One", "Two"]),
    ("<select><option>A<option>B</select>", "select > option", "//select/option", ["A B"], ["A", "B"]),
    ("<dl><dt>Wood<dd>Oak<dt>Cost<dd>Ten</dl>", "dd", "//dd", ["Oak Cost Ten", "Ten"], ["Oak", "Ten"]),
    ("<table><tr><td>A<td>B<tr><td>C<td>D</table>", "tr > td", "//tr/td",
     ["A B C D", "C D"], ["A", "B", "C", "D"]),
    ("<input value=first VALUE=second>", "input::attr(value)", "//input/@value", ["second"], ["first"]),
    ("<a href='x&region' HREF='x®ion'>A</a>", "a::attr(href)", "//a/@href", ["x®ion"], ["x&region"]),
    ("<a href='x®ion' href='x&region'>A</a>", "a::attr(href)", "//a/@href", ["x&region"], ["x®ion"]),
    ("<ul><li>Outer<ul><li>A</li><li>B</li></ul></li></ul>", "li li", "//li//li", ["A", "B"], ["A", "B"]),
]


def run(*args, data=b"", status=0):
    p = subprocess.run([BINARY, *args], input=data, capture_output=True, timeout=15)
    if p.returncode != status or (status == 2 and p.stdout):
        raise AssertionError((args, p.returncode, p.stdout[:200], p.stderr[:200]))
    return p.stdout


def frame(page):
    return json.dumps(page).encode() + b"\n"


def check_attribute_and_blank_repairs():
    # First occurrence wins even if a later duplicate introduces a reference.
    # Exercise quoted '>', bare attributes and whitespace next to the tag.
    samples = (
        ("id=a data-sku=x title='>' class='x   y' class=next", " \t "),
        ("id=a data-sku=x title='>' class='x   y' class='&amp;'", " &#9; "),
        ("id=a data-sku=x title='>' class='x   y' disabled", " \t "),
        ("data-sku=x id=a title='>' class='x   y' ", " &#9; "),
    )
    data = b"".join(frame(f"<p {attrs}>{text}</p>") for attrs, text in samples)
    for condition in ("@class='x   y'", "@title='>'", "text()=' \t '", "@data-sku='x'"):
        rows = run("batch", "xpath", f"//p[{condition}]/@id", REPAIR, data=data)
        assert [json.loads(row) for row in rows.splitlines()] == [
            {"ok": True, "values": ["a"]} for _ in samples
        ], (condition, rows)


def check(work):
    check_attribute_and_blank_repairs()
    page, plan = work / "input.html", work / "plan.json"
    output = work / "rows.json"
    for source, css, xpath, old, new in CASES:
        page.write_text(source, encoding="utf-8")
        for mode, selector in [("css", css), ("xpath", xpath)]:
            plan.write_text(json.dumps({"steps": [{mode: selector}]}), encoding="utf-8")
            for options, expected in [([], old), ([REPAIR], new)]:
                direct = run("extract", page, f"--{mode}", selector, "--values", *options, status=0 if expected else 1)
                assert json.loads(direct) == expected, (source, mode, options, direct)
                result = run("query", page, "--query", plan, *options)
                assert json.loads(result) == {"count": len(expected), "values": expected}
                rows = run("batch", mode, selector, *options, data=frame(source) + frame(""))
                assert [json.loads(row) for row in rows.splitlines()] == [
                    {"ok": True, "values": expected}, {"ok": True, "values": []}]
    page.write_text(GROUPS, encoding="utf-8")
    for mode, selector in [("css", "select > optgroup::attr(label)"), ("xpath", "//select/optgroup/@label")]:
        plan.write_text(json.dumps({"steps": [{mode: selector}]}), encoding="utf-8")
        assert json.loads(run("batch", mode, selector, data=frame(GROUPS))) == {"ok": True, "values": []}
        assert json.loads(run("extract", page, f"--{mode}", selector, "--values", REPAIR)) == ["A", "B"]
        assert json.loads(run("query", page, "--query", plan, REPAIR)) == {"count": 2, "values": ["A", "B"]}
        assert json.loads(run("batch", mode, selector, REPAIR, data=frame(GROUPS))) == {
            "ok": True, "values": ["A", "B"]}
    # A table section can end the last cell and row. The footer total
    # must not become part of the final price in any saved selector API.
    prices = ("<table><thead><tr><th>Code<th>Cost<tbody><tr><td>Oak<td>10"
              "<tr><td>Pine<td>20<tfoot><tr><td>Total<td>30</table>")
    direct_rows = "<table><tr><td>Oak<td>10<tr><td>Pine<td>20<tfoot><tr><td>Total<td>30</table>"
    bold = ("<table><tr><td>Oak<td><b>10</b><tr><td>Pine<td><b>20</b>"
            "<tfoot><tr><td>Total<td><b>30</b></table>")
    for source, mode, selector, expected in [
        (prices, "css", "tbody > tr > td:nth-child(2)", ["10", "20"]),
        (prices, "xpath", "//tbody/tr/td[2]", ["10", "20"]),
        (direct_rows, "css", "table > tr > td:nth-child(2)", ["10", "20"]),
        (direct_rows, "xpath", "//table/tr/td[2]", ["10", "20"]),
        (direct_rows, "xpath", "//table/tfoot/tr/td[2]", ["30"]),
        (bold, "css", "table > tr > td:nth-child(2) b", ["10", "20"]),
        (bold, "xpath", "(//table/tr/td[2]//b)[last()]", ["20"]),
    ]:
        page.write_text(source, encoding="utf-8")
        plan.write_text(json.dumps({"steps": [{mode: selector}]}), encoding="utf-8")
        assert json.loads(run("batch", mode, selector, data=frame(source))) == {"ok": True, "values": []}
        assert json.loads(run("extract", page, f"--{mode}", selector, "--values", REPAIR)) == expected
        assert json.loads(run("query", page, "--query", plan, REPAIR)) == {"count": len(expected), "values": expected}
        assert json.loads(run("batch", mode, selector, REPAIR, data=frame(source))) == {
            "ok": True, "values": expected}
    page.write_text("<ul><li id='a' id='b'>A<li id='c' class='ad'>C</ul>", encoding="utf-8")
    plan.write_text('{"remove":".ad","steps":[{"css":"ul"},{"xpath":"./li/@id"}]}', encoding="utf-8")
    assert json.loads(run("query", page, REPAIR, "--query", plan)) == {"count": 1, "values": ["a"]}
    assert run("extract", page, REPAIR, "--css", "li", "--attr", "id", "--output", output) == b""
    rows = json.loads(output.read_bytes())
    assert [row["data"]["value"] for row in rows] == ["a", "c"]
    assert json.loads(run("extract", page, "--css", ".absent", REPAIR, "--values", status=1)) == []
    for mode, selector in [("css", "li"), ("xpath", "//li")]:
        split = frame(" " * 16384 + "<ul><li>A<li>B</ul>")
        data = split + b"invalid\n" + frame("x" * 2097153) + frame("<ul><li>C</ul>")
        out = run("batch", mode, selector, REPAIR, data=data, status=1)
        assert [json.loads(row) for row in out.splitlines()] == [
            {"ok": True, "values": ["A", "B"]}, {"ok": False, "error": "invalid_json"},
            {"ok": False, "error": "limit"}, {"ok": True, "values": ["C"]}]
    for args in [
        ["batch", "css"], ["batch", "xpath", "//li", REPAIR], ["batch", "css", "["],
        ["batch", "links"], ["batch", "collection"], ["batch", "extract", "--schema", plan],
        ["query", page, "--query", plan, REPAIR], ["extract", page, "--css", "li", REPAIR],
        ["query", page, "--query", plan, "--renderer", plan], ["extract", page, "--baseline", plan],
        ["extract", page, "--schema", plan], ["extract", page, "--memory", plan],
        ["extract", "https://example.invalid", "--css", "li"], ["query", "-", "--query", plan],
        ["xpath", page, "--xpath", "//li"], ["record", page, "--schema", plan],
    ]:
        run(*args, REPAIR, status=2)


with TemporaryDirectory() as tmp:
    check(Path(tmp))
print("Verified default and repaired direct, plan and batch selections, limits and invalid flags")
