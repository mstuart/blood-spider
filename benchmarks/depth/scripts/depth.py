"""Check article depth and CLI failure categories using generated HTML only."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def check(html, status=0, *, text="", error="", as_json=False):
    page.write_bytes(html if isinstance(html, bytes) else html.encode())
    command = [binary, "article", page]
    if not as_json:
        command.append("--text")
    job = subprocess.run(command, capture_output=True, timeout=30)
    stderr = job.stderr.decode()
    message_ok = error in stderr if error else not stderr
    if job.returncode != status or not message_ok:
        raise AssertionError((status, job.returncode, error, stderr[:250]))
    if as_json:
        story = json.loads(job.stdout)
        if (story["text"], story["title"], story["blocks"]) != (text, "Town meeting", 2):
            raise AssertionError("unexpected article JSON")
    elif job.stdout != ((text + "\n").encode() if text else b""):
        raise AssertionError(("unexpected output", job.stdout[:250]))


def wrap(html, count):
    return "<div>" * count + html + "</div>" * count


binary = Path(sys.argv[1]).resolve()
lead = "Drivers will take a new route along the river while a small bridge is repaired."
tail = "Work on the stone wall begins when the rain stops."
story = f"<article><h1>Town meeting</h1><p>{lead}</p><p>{tail}</p></article>"
with TemporaryDirectory() as work:
    page = Path(work) / "page.html"
    for depth in (128, 129, 512, 1024):
        # Include the open article and paragraph in the depth count.
        for mode in (False, True):
            check(wrap(story, depth - 2), text=lead + "\n\n" + tail, as_json=mode)
    check(wrap(f"<nav>{story}</nav>", 512), 1)
    check(wrap(story + story, 512), 1)
    check(wrap(story, 1023), 2, error="nesting exceeds 1024 levels")
    check("<p>ok</p>" * 20000, 1)
    check("<p>ok</p>" * 20001, 2, error="more than 20000 nonempty passages")
    check("<br>" * 100000, 1)
    check("<br>" * 100001, 2, error="more than 100000 descendants")
    check("<![broken]>", 2, error="ExtractError.Html")
    check("x" * 2097153, 2, error="at most 2097152 bytes")
    check(b"\xff", 2, error="not valid UTF-8")
print("Synthetic article depth, rejection and input checks passed")
