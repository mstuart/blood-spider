"""Rank saved HTML files for manual review using article and prose word counts.

Errors come first, then pages where both readers found zero words. Remaining
pages rank by the absolute count difference divided by the larger count.
Equal lengths can hide different text. Exit 2 for errors, 1 for any zero count
otherwise, and 0 for complete reads. Python 3.10+. Set SPIDER_BIN to choose the executable.
"""

import argparse
from contextlib import contextmanager, nullcontext
import heapq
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
    text = html.decode("utf-8")
    frame = json.dumps(text, ensure_ascii=False).encode("utf-8")
    if len(frame) > 4 * 1024 * 1024:
        raise ValueError("encoded batch line exceeds 4 MiB")
    return text, frame + b"\n"


def read_once(binary, mode, frame):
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
    return text


@contextmanager
def worker(start, extract, spider_error):
    """Start on the first valid page. Replace a failed worker on the next one."""
    session = None

    def read(html):
        nonlocal session
        try:
            if session is None:
                session = start()
            return extract(session, html)
        except spider_error as exc:
            if exc.page_error is not None:
                raise ValueError("reader reported an error") from exc
            # The client aborts a broken session. Keep the other reader alive.
            session = None
            raise ValueError("reader session failed") from exc

    try:
        yield read
    finally:
        if session is not None:
            session.close()


@contextmanager
def persistent_readers(binary):
    # The package imports its CLI helper. Loading __init__.py as an
    # isolated script would lose that sibling under python -IBS.
    source = Path(__file__).resolve().parents[1] / "bindings/python"
    package = source / "blood_spider"
    requirement = "--persistent requires the matching local client in bindings/python/blood_spider"
    files = (package / "__init__.py", package / "_cli.py")
    if not all(path.is_file() and path.resolve() == path for path in files):
        raise ValueError(requirement)
    sys.path.insert(0, str(source))
    try:
        import blood_spider
        from blood_spider import _cli

        if (Path(blood_spider.__file__).resolve(), Path(_cli.__file__).resolve()) != files:
            raise ValueError(requirement)
        client = blood_spider.Spider(binary, timeout=15)
        error = blood_spider.SpiderError
        article_session, prose_session = client.article_session, client.prose_session
    except (ImportError, AttributeError) as exc:
        raise ValueError(requirement) from exc
    finally:
        sys.path.pop(0)
    try:
        with (
            worker(article_session, lambda s, html: s.article(html).text, error) as article,
            worker(prose_session, lambda s, html: s.prose(html), error) as prose,
        ):
            yield {"article": article, "prose": prose}
    except error as exc:
        # A failed final exit check makes the ranking unreliable.
        raise ValueError("Spider session failed at shutdown") from exc


def inspect(binary, name, readers=None):
    row = dict(file=name, status="error", article_words=None, prose_words=None, gap=None)
    try:
        html, frame = snapshot(name)  # Both readers see the same bytes.
    except (OSError, ValueError) as exc:
        return {**row, "error": str(exc)}
    for mode in ("article", "prose"):
        try:
            text = readers[mode](html) if readers else read_once(binary, mode, frame)
            row[mode + "_words"] = sum(1 for _ in re.finditer(r"\w+", text.lower()))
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
    parser.add_argument("--persistent", action="store_true",
                        help="reuse two offline workers via this checkout's Python client")
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    if args.budget < 1:
        parser.error("--budget must be positive")
    binary = os.environ.get("SPIDER_BIN", "./spider.exe" if os.name == "nt" else "./spider")
    incomplete = 0

    def results(readers):
        nonlocal incomplete
        for name in args.files:
            row = inspect(binary, name, readers)
            incomplete += row["status"] != "ok"
            yield row

    # nlargest preserves input order for ties and retains at most the budget.
    priority = {"error": 2, "both_empty": 1}
    sessions = persistent_readers(binary) if args.persistent else nullcontext()
    try:
        with sessions as readers:
            rows = heapq.nlargest(
                args.budget, results(readers), key=lambda r: (priority.get(r["status"], 0), r["gap"])
            )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    for row in rows:
        print(json.dumps(row))
    omitted = incomplete - sum(r["status"] != "ok" for r in rows)
    if omitted:
        unit = "file" if omitted == 1 else "files"
        print(f"{omitted} more {unit} had errors or empty results beyond the budget.", file=sys.stderr)
    return {"error": 2, "ok": 0}.get(rows[0]["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
