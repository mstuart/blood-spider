"""Check an article from one saved HTML file with Python 3.10+."""

import json
import os
from pathlib import Path
import subprocess
import sys


def snapshot(name):
    path = Path(name)
    if "://" in name or name.startswith(("//", "\\\\")) or not path.is_file():
        raise ValueError("expected a local file")
    with path.open("rb") as source:
        html = source.read(2 * 1024 * 1024 + 1)
    if len(html) > 2 * 1024 * 1024:
        raise ValueError("HTML exceeds 2 MiB")
    frame = json.dumps(html.decode("utf-8"), ensure_ascii=False).encode("utf-8")
    if len(frame) > 4 * 1024 * 1024:
        raise ValueError("encoded batch line exceeds 4 MiB")
    return frame + b"\n"


def read(frame, attempt, *flags):
    binary = os.environ.get("SPIDER_BIN", "./spider.exe" if os.name == "nt" else "./spider")
    proc = subprocess.run([binary, "batch", "article", *flags], input=frame,
                          capture_output=True, timeout=15)
    attempt["exit"] = proc.returncode
    if proc.stderr:
        attempt["stderr"] = proc.stderr.decode("utf-8", errors="replace").strip()
    if proc.returncode not in (0, 1):
        raise ValueError("Spider could not finish the batch")
    reply = json.loads(proc.stdout)
    if not isinstance(reply, dict) or reply.get("ok") is not (proc.returncode == 0):
        raise ValueError("unexpected batch status")
    if "error" in reply:
        raise ValueError(reply["error"])
    story = reply.get("article")
    if not isinstance(story, dict) or not isinstance(story.get("text"), str):
        raise ValueError("missing article text")
    text, blocks = story["text"], story.get("blocks")
    if type(blocks) is not int:
        raise ValueError("missing article block count")
    if reply["ok"]:
        if blocks < 1 or not text.strip():
            raise ValueError("success without an article body")
        attempt.update(blocks=blocks, excerpt=text[:512], truncated=len(text) > 512)
    elif blocks == 0 and text == "":
        attempt["article"] = story  # Preserve the empty response, including its metadata.
    else:
        raise ValueError("unexpected nonempty article on failure")
    return reply["ok"]


def verify(name):
    report = {"file": name, "status": "error", "original": {}, "retry": None}
    try:
        frame = snapshot(name)
        if read(frame, report["original"]):
            report["status"] = "ordinary"
        else:
            report["retry"] = {}
            recovered = read(frame, report["retry"], "--resolve-streams")
            report["status"] = "recovered" if recovered else "empty"
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        report["error"] = str(exc)
    return report


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 examples/verify_story.py FILE.html", file=sys.stderr)
        sys.exit(2)
    result = verify(sys.argv[1])
    print(json.dumps(result))
    sys.exit({"ordinary": 0, "recovered": 0, "empty": 1, "error": 2}[result["status"]])
