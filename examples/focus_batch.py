"""Run one offline reader for several saved UTF-8 pages. Python 3.10+."""

import json
import os
from pathlib import Path
import subprocess
import sys


def request(worker, path):
    with path.open("rb") as source:
        html = source.read(2 * 1024 * 1024 + 1)
    if len(html) > 2 * 1024 * 1024:
        return {"status": "error", "error": "file_too_large"}
    try:
        text = html.decode("utf-8")
    except UnicodeDecodeError:
        return {"status": "error", "error": "invalid_utf8"}
    # Each input line is a JSON string. Keep the filename here in the client.
    frame = json.dumps(text, ensure_ascii=False).encode("utf-8")
    worker.stdin.write(frame + b"\n")
    worker.stdin.flush()
    reply = worker.stdout.readline()
    if not reply.endswith(b"\n"):
        raise RuntimeError("incomplete response from Spider")
    result = json.loads(reply)
    if not isinstance(result, dict):
        raise RuntimeError("unexpected response from Spider")
    if result.get("ok") is True and isinstance(result.get("markdown"), str) and result["markdown"]:
        return {"status": "ok", "markdown": result["markdown"]}
    if result == {"ok": False, "markdown": ""}:
        return {"status": "empty"}
    if result.get("ok") is False and isinstance(result.get("error"), str):
        return {"status": "error", "error": result["error"]}
    raise RuntimeError("unexpected response from Spider")


def main(names):
    if not names:
        print("Usage: python3 examples/focus_batch.py FILE.html ...", file=sys.stderr)
        return 2
    binary = os.environ.get("SPIDER_BIN", "./spider.exe" if os.name == "nt" else "./spider")
    command = [binary, "batch", "markdown", "--focus"]
    incomplete = False
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as worker:
        for name in names:
            try:
                result = request(worker, Path(name))
            except FileNotFoundError:
                result = {"status": "error", "error": "file_not_found"}
            incomplete |= result["status"] != "ok"
            print(json.dumps({"file": name, **result}), flush=True)
        worker.stdin.close()
        code = worker.wait()
    if code not in (0, 1) or (code == 1 and not incomplete):
        raise RuntimeError(f"unexpected Spider exit code {code}")
    return int(incomplete)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, RuntimeError, ValueError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
