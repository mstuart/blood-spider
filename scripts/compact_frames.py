"""Exercise HTTPS frame compaction offline. Run python3 -B scripts/compact_frames.py ./spider."""

import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool.test import FRAME, PAGE, ROBOTS

ORIGIN = "https://127.0.0.1:1"
CHILDREN = [f"/{n}" for n in range(1, 17)]
INDEX = "".join(f'<a href="{path}">Next</a>' for path in CHILDREN)
CONTENT_TYPE = b"text/html"
THRESHOLD = 16 * 1024


def page(path):
    # Size the entire wire frame, including the header and Content-Type.
    # Place boundaries below, at and above the buffer compaction threshold.
    sizes = (THRESHOLD, THRESHOLD - 1, THRESHOLD + 1, 127, 4 * THRESHOLD + 9)
    size = sizes[(int(path[1:]) - 1) % len(sizes)]
    length = size - FRAME.size - len(CONTENT_TYPE)
    return f"<h1>{path}</h1>".ljust(length - 1, "x") + "!"


def frame(body, content_type=CONTENT_TYPE):
    data = body.encode()
    return FRAME.pack(0, 200, len(content_type), 0, 0, 0, len(data)) + content_type + data


def request(protocol, paths, limit, jobs=None):
    header = sys.stdin.buffer.readline().split()
    assert header[0].decode() == protocol and int(header[1]) == len(paths), header
    assert int(header[3]) == limit
    assert header[4:] == ([] if jobs is None else [str(jobs).encode()])
    for path in paths:
        assert sys.stdin.buffer.readline() == f"{ORIGIN}{path}\n".encode()


def worker(mode):
    """Return one robots response, the index, and a single window of pages."""
    output = sys.stdout.buffer
    request("BSP1", ["/robots.txt"], ROBOTS)
    output.write(frame("User-agent: *\nAllow: /\n", b"text/plain"))
    output.flush()
    request("BSP1", ["/"], PAGE)
    output.write(frame(INDEX))
    output.flush()
    request("BSW1", CHILDREN, PAGE, jobs=4)
    frames = [frame(page(path)) for path in CHILDREN]
    if mode == "short-header":
        frames[-1] = frames[-1][:FRAME.size - 1]
    elif mode == "short-body":
        frames[-1] = frames[-1][:-1]
    # Split a header across writes and include the next frame's prefix in
    # the previous write. Readers must also handle coalesced pipe writes.
    wire = b"".join(frames)
    chunk = THRESHOLD + 7
    for offset in range(0, len(wire), chunk):
        output.write(wire[offset:offset + chunk])
        output.flush()


def check(binary, helper, mode):
    command = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--worker", mode]
    helper.write_text(f"#!/bin/sh\nexec {shlex.join(command)}\n")
    helper.chmod(0o700)
    run = subprocess.run(
        [binary, "crawl", ORIGIN + "/", "--https-pool", helper, "--jobs", "4",
         "--window", "16", "--depth", "1", "--limit", "17", "--stream",
         "--retries", "0", "--delay-ms", "0"],
        cwd=helper.parent, capture_output=True, timeout=15,
    )
    expected = [("/", INDEX)]
    if mode == "complete":
        assert run.returncode == 0, run.stderr
        expected.extend((path, page(path)) for path in CHILDREN)
    else:
        # A bad final frame must not publish any part of its window.
        assert run.returncode == 2 and b"CrawlError.Transport" in run.stderr, run.stderr
    rows = [json.loads(line) for line in run.stdout.splitlines()]
    assert len(rows) == len(expected), (mode, len(rows))
    for row, (path, body) in zip(rows, expected):
        assert row["url"] == ORIGIN + path and row["status"] == 200, (mode, path)
        assert row["depth"] == (0 if path == "/" else 1), (mode, path)
        assert row["html"] == body, (mode, path, len(row["html"]))


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        worker(sys.argv[2])
    else:
        executable = Path(sys.argv[1]).resolve(strict=True)
        with tempfile.TemporaryDirectory() as directory:
            for scenario in ("complete", "short-header", "short-body"):
                check(executable, Path(directory) / "worker", scenario)
        print("Verified HTTPS frame boundaries and rejection of truncated windows")
