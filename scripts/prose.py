"""Check the public prose commands, record framing, limits and Markdown output."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

BIN = Path(sys.argv[1]).resolve(strict=True)
PAGE = Path(__file__).resolve().parents[1] / "examples" / "prose.html"
RAW = PAGE.read_text(encoding="utf-8")
FIRST = "The ferry leaves the east pier every half hour."
LAST = "Check the timetable before you leave."
TEXT = f"{FIRST}\nLast crossing\n{LAST}"
MARKDOWN = (
    "The ferry leaves the **east pier** every half hour.\n\n"
    "## Last crossing\n\nCheck the [timetable](/timetable) before you leave.\n"
)


def call(*args, expected=0, data=None):
    reply = subprocess.run(
        [BIN, *args], capture_output=True, timeout=25, text=True,
        input=data, encoding="utf-8", check=False
    )
    assert reply.returncode == expected, (args, reply.returncode, reply.stderr[:200])
    return reply.stdout


def check_titles():
    title = "Crossing times"
    bare = f"<article><h1>{title}</h1></article>"
    duplicate = RAW.replace(f"<h1>{title}</h1>", f"<h1>{title}</h1><h1>Second</h1>")
    frames = [RAW, bare, duplicate, False, RAW]
    data = "".join(json.dumps(x) + "\n" for x in frames)
    for flags, key, body, prefix in [
        ([], "text", TEXT, title + "\n"),
        (["--markdown"], "markdown", MARKDOWN, f"# {title}\n\n"),
    ]:
        expected = prefix + body
        assert call("prose", PAGE, "--include-title", *flags) == expected.rstrip("\n") + "\n"
        rows = call("batch", "prose", *flags, "--include-title", data=data, expected=1)
        first, empty, ambiguous, bad, last = map(json.loads, rows.splitlines())
        assert first == last == {"ok": True, key: expected}
        assert empty == {"ok": False, key: ""}
        assert ambiguous == {"ok": True, key: body}
        assert bad == {"ok": False, "error": "expected_string"}
    large = json.dumps(RAW + " " * (2 << 20)) + "\n"
    row = call("batch", "prose", "--include-title", data=large, expected=1)
    assert json.loads(row) == {"ok": False, "error": "limit"}
    row = call("batch", "prose", "--include-title", "--large-file", "--markdown", data=large)
    assert json.loads(row) == {"ok": True, "markdown": f"# {title}\n\n{MARKDOWN}"}
    call("prose", PAGE, "--include-title", "--include-title", expected=2)
    call("batch", "prose", "--include-title", "--include-title", data="", expected=2)
    for mode in ("collection", "article", "markdown"):
        call(mode, PAGE, "--include-title", expected=2)
        call("batch", mode, "--include-title", data="", expected=2)


def check_postback_limits():
    # The heading occupies a block too. BRs inside the first paragraph
    # become soft lines rather than separate Markdown blocks.
    line = ("The bridge across the river opened for inspection after a month of repairs. " * 4).strip()
    start = "<form method=post><input type=hidden name=__VIEWSTATE>"
    long_story = "<div><h2>The bridge reopens today</h2><p>" + "<br><br>".join([line] * 3) + "</p>"
    poll = "<div id=poll><input type=radio></div>"
    column = poll + "<div class=main-content><h3>Bridge inspection</h3>" + f"<p>{line}</p>" * 5
    for body, count in [(long_story, 19998), (column, 19994)]:
        pages = [start + body + "<p>x</p>" * n + "</div></form>" for n in (count, count + 1)]
        data = "".join(json.dumps(page) + "\n" for page in [*pages, RAW])
        for flags, key, separator in [([], "text", "\n"), (["--markdown"], "markdown", "\n\n")]:
            rows = call("batch", "prose", *flags, data=data, expected=1)
            full, excess, after = map(json.loads, rows.splitlines())
            assert full["ok"] and len(full[key].rstrip().split(separator)) == 20000
            assert excess == {"ok": False, key: ""}
            assert after == {"ok": True, key: MARKDOWN if flags else TEXT}


def check_article_table():
    page = PAGE.with_name("prose-table.html")
    first = "The harbour office counted vehicles on both ferries during the morning rush."
    last = "Crews will repeat the count next month when the summer timetable starts."
    table = "| Route | Cars | Buses |\n| --- | --- | --- |\n| North | 41 | 3 |\n| South | 29 | 5 |"
    md = f"{first}\n\n{table}\n\n{last}\n"
    assert call("prose", page, "--markdown") == md
    assert call("prose", page) == f"{first}\nRoute Cars Buses North 41 3 South 29 5\n{last}\n"
    data = json.dumps(page.read_text(encoding="utf-8")) + "\n"
    assert json.loads(call("batch", "prose", "--markdown", data=data)) == {"ok": True, "markdown": md}
    values = call("extract", page, "--css", "tbody > tr > td:nth-child(2)", "--values")
    assert json.loads(values) == ["41", "29"]


check_titles()
check_article_table()
check_postback_limits()
with tempfile.TemporaryDirectory() as root:
    page = Path(root) / "sample.html"
    output = Path(root) / "out.md"
    page.write_text("<nav><p>Home</p></nav>", encoding="utf-8")
    for flags, key, want in [([], "text", TEXT), (["--markdown"], "markdown", MARKDOWN)]:
        single = want if flags else want + "\n"
        assert call("prose", PAGE, *flags) == single
        assert call("prose", page, *flags, expected=1) == ""
        assert call("prose", PAGE, *flags, "--output", output) == ""
        assert output.read_text(encoding="utf-8") == single
        output.unlink()
        frames = [RAW, "", False, RAW]
        data = "".join(json.dumps(x) + "\n" for x in frames)
        rows = call("batch", "prose", *flags, data=data, expected=1)
        a, b, c, d = map(json.loads, rows.splitlines())
        assert a == d == {"ok": True, key: want}
        assert b == {"ok": False, key: ""}
        assert c == {"ok": False, "error": "expected_string"}
        assert call("batch", "prose", *flags, expected=2, data=json.dumps(RAW)) == ""
    page.write_text(RAW + " " * (2 << 20), encoding="utf-8")
    call("prose", page, expected=2)
    assert call("prose", page, "--large-file", "--markdown") == MARKDOWN
    assert call("prose", page, "--large-file", "--include-title", "--output", output) == ""
    assert output.read_text(encoding="utf-8") == f"Crossing times\n{TEXT}\n"
    page.write_text(" " * ((4 << 20) + 1), encoding="utf-8")
    call("prose", page, "--large-file", expected=2)
    for option in ("--main", "--text", "--filter-controls"):
        call("prose", PAGE, option, expected=2)
        call("batch", "prose", option, expected=2, data="")
    call("markdown", PAGE, "--markdown", expected=2)

print("Verified prose, optional titles, inline Markdown, empty input, size limits, and batch framing")
