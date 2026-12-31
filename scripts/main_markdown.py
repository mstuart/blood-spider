"""Check single-file and batch Markdown collection against known text and structure."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

EXE = Path(sys.argv[1]).resolve(strict=True)
SAMPLE = """<nav>Catalog</nav>
<main>
  <h1>Sunday service</h1>
  <p>Take the <a href="/lines/n">north line</a>.</p>
  <pre><code>times = [11, 14]</code></pre>
  <table><tr><th>Stop</th></tr><tr><td>Market</td></tr></table>
  <aside>Offer</aside>
</main><footer>Contact</footer>"""


def call(*args, data=None, code=0):
    reply = subprocess.run(
        [EXE, *args], input=data, text=True, capture_output=True, timeout=30, check=False
    )
    assert reply.returncode == code, (args, reply.returncode, reply.stderr)
    return reply.stdout


with TemporaryDirectory() as tmp:
    page = Path(tmp) / "list.html"
    page.write_text(SAMPLE)
    whole = call("markdown", page)
    body = call("markdown", page, "--main")
    for omitted in ("Catalog", "Offer", "Contact"):
        assert omitted in whole and omitted not in body, (whole, body)
    for kept in ("# Sunday service", "[north line](/lines/n)", "times = [11, 14]", "| Market |"):
        assert kept in whole and kept in body, body
    assert call("markdown", page, "--main", "--large-file") == body
    frames = [SAMPLE, "<nav>Index</nav>", 3, SAMPLE]
    out = call("batch", "markdown", "--main", data="".join(json.dumps(s) + "\n" for s in frames), code=1)
    a, empty, invalid, b = map(json.loads, out.splitlines())
    assert a == b == {"ok": True, "markdown": body}
    assert empty == {"ok": False, "markdown": ""}
    assert not invalid["ok"] and invalid["error"] == "expected_string"
    assert call("batch", "markdown", "--large-file", "--large-file", data="", code=2) == ""
    assert call("markdown", page, "--main", "--main", code=2) == ""
    assert call("article", page, "--main", code=2) == ""
    assert call("markdown", "https://example.invalid", "--large-file", code=2) == ""
print("Verified Markdown links, code, tables, empty pages, file bounds and isolated frames")
