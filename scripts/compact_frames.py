"""Exercise HTTPS frame compaction offline. Run python3 -B scripts/compact_frames.py ./spider."""

import gzip
import json
import os
import random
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
LARGE = 256 * 1024
SHORT = ("short", "store-short", "store-ordinary", "store-delayed")


def page(path):
    # Mix scratch compaction boundaries with body lengths just below,
    # at and above 256 KiB, including a full-size frame.
    if path == "/10":
        # Hex keeps the decoded bytes valid UTF-8 and compression leaves
        # more than 256 KiB of data after compression.
        return random.Random(10).randbytes(LARGE).hex()
    overhead = FRAME.size + len(CONTENT_TYPE)
    sizes = (THRESHOLD - overhead, LARGE, THRESHOLD - overhead - 1,
             LARGE + 1, THRESHOLD - overhead + 1, LARGE - 1, 127, PAGE)
    length = sizes[(int(path[1:]) - 1) % len(sizes)]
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


def offer_store(mode):
    # A trusted substitute helper exercises the client's negotiation. A
    # matching name alone must never cause an external read.
    name = "unrelated" if mode == "wrong-name" else "spider-bsm1"
    fd = os.memfd_create(name)
    if fd != 3:
        os.dup2(fd, 3)
        os.close(fd)
    os.ftruncate(3, PAGE * 16 - int(mode == "short-store"))
    return 3


def handoff(frames, fd):
    # Use the on-wire (possibly compressed) size, not decompressed size.
    packets = []
    for index, packet in enumerate(frames):
        *_, length = FRAME.unpack(packet[:FRAME.size])
        if length >= 65536:
            assert os.pwrite(fd, packet[-length:], index * PAGE) == length
            packet = packet[:-length]
        packets.append(packet)
    return packets


def worker(mode):
    """Check the negotiated protocol and return synthetic responses in discovery order."""
    output = sys.stdout.buffer
    request("BSP1", ["/robots.txt"], ROBOTS)
    offered = mode.startswith("store-")
    shared = offered and mode != "store-ordinary"
    if offered or mode in ("short-store", "wrong-name"):
        fd = offer_store(mode)
    policy = "User-agent: *\nAllow: /\n"
    if mode == "store-delayed":
        # A verified offer is visible now, but a robots redirect must still use BSP1.
        location = b"/rules"
        output.write(FRAME.pack(0, 302, 0, len(location), 0, 0, 0) + location)
        output.flush()
        request("BSP1", ["/rules"], ROBOTS)
        policy += "Crawl-delay: 0.01\n"
    output.write(frame(policy, b"text/plain"))
    output.flush()
    request("BSM1" if shared else "BSP1", ["/"], PAGE, jobs=1 if shared else None)
    output.write(frame(INDEX))
    output.flush()
    if mode in SHORT:
        # Four active requests, then two reusing the first two store slots.
        # A positive crawl delay forces single requests throughout.
        width = 1 if mode == "store-delayed" else 4
        for start in range(0, 6, width):
            paths = CHILDREN[start:min(start + width, 6)]
            request("BSM1" if shared else "BSP1", paths, PAGE, jobs=len(paths) if shared else None)
            packets = [frame(page(path)) for path in paths]
            output.write(b"".join(handoff(packets, fd) if shared else packets))
            output.flush()
        return
    request("BSM1" if shared else "BSW1", CHILDREN, PAGE, jobs=4)
    frames = [frame(page(path)) for path in CHILDREN]
    compressed = gzip.compress(page("/10").encode(), mtime=0)
    assert LARGE < len(compressed) < PAGE
    headers = CONTENT_TYPE.ljust(8192) + b"/" * 8192 + b"0" * 8192 + b"gzip"
    frames[9] = FRAME.pack(0, 200, 8192, 8192, 8192, 4, len(compressed)) + headers + compressed
    if mode in ("mixed", "store-mixed"):
        frames[1] = FRAME.pack(1, 0, 0, 0, 0, 0, 0)
        frames[12] = FRAME.pack(2, 0, 0, 0, 0, 0, 0)
    elif mode == "long-body":
        frames[-1] = FRAME.pack(0, 200, 0, 0, 0, 0, PAGE + 1)
    elif mode == "long-field":
        frames[-1] = FRAME.pack(0, 200, 8193, 0, 0, 0, 0)
    elif mode == "bad-error":
        frames[-1] = FRAME.pack(1, 0, 0, 0, 0, 0, 1) + b"x"
    elif mode == "bad-field":
        frames[-1] = frame(page(CHILDREN[-1]), b"text/html\n")
    elif mode == "short-header":
        frames[-1] = frames[-1][:FRAME.size - 1]
    elif mode == "short-body":
        frames[-1] = frames[-1][:-1]
    if shared:
        frames = handoff(frames, fd)
        if mode == "store-cut-header":
            frames[-1] = frames[-1][:FRAME.size - 1]
        if mode == "store-cut-file":
            # Simulate a broken helper. The bundled worker seals its store.
            os.ftruncate(fd, PAGE * 16 - 1)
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
    extra = ["--keep-going"] if mode in ("mixed", "store-mixed") else []
    children = CHILDREN[:6] if mode in SHORT else CHILDREN
    if mode != "store-ordinary":
        extra += ["--window", "4" if mode in SHORT else "16"]
    run = subprocess.run(
        [binary, "crawl", ORIGIN + "/", "--https-pool", helper, "--jobs", "4",
         "--depth", "1", "--limit", str(1 + len(children)), "--stream",
         "--retries", "0", "--delay-ms", "0", *extra],
        cwd=helper.parent, capture_output=True, timeout=15,
    )
    expected = [("/", INDEX)]
    if mode in (*SHORT, "complete", "mixed", "store-complete", "store-mixed", "short-store", "wrong-name"):
        mode = mode.removeprefix("store-")
        assert run.returncode == int(mode == "mixed"), run.stderr
        expected.extend((path, page(path)) for path in children if mode != "mixed" or path not in ("/2", "/13"))
    else:
        # A bad final frame must not publish any part of its window.
        error = b"CrawlError.Limit" if mode == "long-body" else b"CrawlError.Transport"
        assert run.returncode == 2 and error in run.stderr, run.stderr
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
            for scenario in ("short", "complete", "mixed", "bad-field", "bad-error",
                             "long-field", "long-body", "short-header", "short-body"):
                check(executable, Path(directory) / "worker", scenario)
            if sys.platform == "linux" and hasattr(os, "memfd_create") and Path("/proc/self/fd").is_dir():
                for scenario in (*SHORT[1:], "store-complete", "store-mixed", "store-cut-header", "store-cut-file",
                                 "wrong-name", "short-store"):
                    check(executable, Path(directory) / "worker", scenario)
        print("Verified HTTPS frame sizes, mixed failures, compression and truncated windows")
