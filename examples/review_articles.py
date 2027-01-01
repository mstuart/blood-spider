"""Rank saved HTML files for manual review using article and prose word counts.

Errors come first, then pages where both readers found zero words. Remaining
pages rank by the absolute count difference divided by the larger count.
Equal lengths can hide different text. Exit 2 for errors, 1 for any zero count
otherwise, and 0 for complete reads. Python 3.10+. Set SPIDER_BIN to choose the executable.
"""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def snapshot(name):
    path = Path(name)
    if "://" in name or name.startswith(("//", "\\\\")):
        raise ValueError("expected a local path")
    if not path.is_file():
        raise ValueError("missing or unreadable file")
    with path.open("rb") as source:
        html = source.read(2 * 1024 * 1024 + 1)
    if len(html) > 2 * 1024 * 1024:
        raise ValueError("HTML exceeds 2 MiB")
    frame = json.dumps(html.decode("utf-8"), ensure_ascii=False).encode("utf-8")
    if len(frame) > 4 * 1024 * 1024:
        raise ValueError("encoded batch line exceeds 4 MiB")
    return frame + b"\n"


def count(binary, mode, frame):
    proc = subprocess.run([binary, "batch", mode], input=frame, capture_output=True, timeout=15)
    if proc.returncode not in (0, 1):
        raise ValueError(f"Spider exited with {proc.returncode}")
    reply = json.loads(proc.stdout)
    if not isinstance(reply, dict) or reply.get("ok") is not (proc.returncode == 0):
        raise ValueError("invalid reader status")
    if "error" in reply:
        raise ValueError("reader reported an error")
    body = reply.get("article") if mode == "article" else reply
    text = body.get("text") if isinstance(body, dict) else None
    if not isinstance(text, str) or bool(text) != reply["ok"]:
        raise ValueError("invalid reader text")
    return sum(1 for _ in re.finditer(r"\w+", text.lower()))


def inspect(binary, name):
    row = dict(file=name, status="error", article_words=None, prose_words=None, gap=None)
    try:
        frame = snapshot(name)  # Both readers see the same bytes.
    except (OSError, ValueError) as exc:
        return {**row, "error": str(exc)}
    for mode in ("article", "prose"):
        try:
            row[mode + "_words"] = count(binary, mode, frame)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            row[mode + "_error"] = str(exc)
    a, p = row["article_words"], row["prose_words"]
    if a is None or p is None:
        return row
    if a == p == 0:
        return {**row, "status": "both_empty"}
    row["status"] = "article_empty" if not a else "prose_empty" if not p else "ok"
    row["gap"] = abs(a - p) / max(a, p)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budget", required=True, type=int, help="maximum number of JSONL records")
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    if args.budget < 1:
        parser.error("--budget must be positive")
    binary = os.environ.get("SPIDER_BIN", "./spider.exe" if os.name == "nt" else "./spider")
    rows = [inspect(binary, name) for name in args.files]
    # Python's stable sort preserves input order for ties.
    priority = {"error": 2, "both_empty": 1}
    rows.sort(key=lambda r: (priority.get(r["status"], 0), r["gap"]), reverse=True)
    for row in rows[:args.budget]:
        print(json.dumps(row))
    omitted = sum(r["status"] != "ok" for r in rows[args.budget:])
    if omitted:
        unit = "file" if omitted == 1 else "files"
        print(f"{omitted} more {unit} had errors or empty results beyond the budget.", file=sys.stderr)
    return {"error": 2, "ok": 0}.get(rows[0]["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
