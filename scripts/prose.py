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
    page.write_text(" " * ((4 << 20) + 1), encoding="utf-8")
    call("prose", page, "--large-file", expected=2)
    for option in ("--main", "--text", "--filter-controls"):
        call("prose", PAGE, option, expected=2)
        call("batch", "prose", option, expected=2, data="")
    call("markdown", PAGE, "--markdown", expected=2)

print("Verified prose, inline Markdown, empty input, size limits, and batch framing")
