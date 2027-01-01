"""Confirm HTTPS prefix output, ordered redirects and limits with a loopback helper."""

import gzip
import json
import shlex
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from compact_frames import FRAME, LARGE, ORIGIN, ROBOTS, frame, request
from window import origin, trial

from interrupted import InterruptedReply, check_interrupted
from pool.test import PAGE, Fixture, environment, tls_server


class Pages(InterruptedReply, Fixture):
    def respond(self, site, path):
        headers = {}
        status = 200
        if path == "/robots.txt":
            data = b"User-agent: *\nDisallow: /blocked\n"
        elif path == "/":
            count = site.window + 1 if site.mode == "incomplete" else 17
            data = b"".join(f'<a href="/{i}">next</a>'.encode() for i in range(1, count + 1))
        elif site.mode == "incomplete" and path == f"/{site.window}":
            return self.incomplete(site.status, site.status == 503)
        elif site.mode == "limit":
            data = site.packed
            headers["Content-Encoding"] = "gzip"
        elif path == "/17" and site.mode == "hold":
            # A buffered client cannot produce child 1 until after this wait.
            site.early = site.release.wait(8)
            data = path.encode()
        elif site.mode == "backoff" and path == "/3":
            headers["Retry-After"] = "10"
            status, data = 429, b"busy"
        elif site.mode == "redirect" and path in ("/3", "/5", "/9"):
            headers["Location"] = {"/3": "/other", "/5": "/blocked", "/9": "/15"}[path]
            status, data = 302, b""
        else:
            data = path.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html")
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def streamed(cmd, **kwargs):
    # communicate() can read directly from the file descriptor. Do not
    # let readline() prefetch later rows into a separate Python buffer.
    return subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0, **kwargs
    )


def check_combined_write():
    payload = b"".join(f"{i}\n".encode() for i in range(18))
    cmd = [sys.executable, "-IB", "-c", f"import os; os.write(1, {payload!r})"]
    with streamed(cmd) as proc:
        prefix = proc.stdout.readline() + proc.stdout.readline()
        rest, err = proc.communicate(timeout=10)
        assert proc.returncode == 0 and prefix + rest == payload, (prefix, rest, err)


def check(binary, pool, folder, site, mode, window=17):
    site.mode = mode
    site.clients.clear()
    site.release.clear()
    site.early = False
    stats = folder / mode
    stats.write_text("prior")
    cmd = [binary, "crawl", site.url + "/", "--stream", "--depth", "1", "--limit", "18",
           "--window", str(window), "--https-pool", pool, "--jobs", "1", "--delay-ms", "0",
           "--rolling", "--retries", "0", "--stats", stats]
    with streamed(cmd, env=environment(CURL_CA_BUNDLE=site.ca)) as proc:
        first = []
        if mode == "hold":
            def read_prefix():
                first.extend([proc.stdout.readline(), proc.stdout.readline()])
                site.release.set()

            reader = threading.Thread(target=read_prefix)
            reader.start()
            reader.join(15)
            if reader.is_alive():
                proc.kill()
                reader.join()
                raise AssertionError("no early output")
        try:
            rest, err = proc.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise
    urls = [json.loads(line)["url"] for line in first + rest.splitlines()]
    visits = [path for path, *_ in site.clients]
    assert visits[:2] == ["/robots.txt", "/"]
    assert "/blocked" not in visits
    if mode == "backoff" or (mode == "limit" and window > 16):
        assert proc.returncode == 2 and stats.read_text() == "prior", (mode, err)
        if mode == "backoff":
            assert visits[2:] == ["/1", "/2", "/3"], visits
            assert 1 <= len(urls) <= 3
        else:
            assert len(urls) == 17 and b"Limit" in err, (err, len(urls))
        assert urls == [site.url + p for p in visits[1:1 + len(urls)]]
    else:
        assert proc.returncode == 0, (err, visits)
        expected = ["/"] + [f"/{i}" for i in range(1, 18)]
        if mode == "redirect":
            assert visits[1:] == expected + ["/other"], visits
            expected[3] = "/other"
            expected.remove("/5")
            expected.remove("/9")
        elif mode == "limit":
            # A fresh frame budget applies to the 17th full-size child.
            assert all(len(json.loads(line)["html"]) == PAGE for line in rest.splitlines()[1:])
        else:
            assert site.early, "first child appeared only after the last response"
        assert urls == [site.url + p for p in expected], (urls, expected)
        assert json.loads(stats.read_text())["succeeded"] == len(expected)


def check_incomplete(binary, pool, folder, site, window, status):
    # The helper has already admitted the last URL. Only the returned frame
    # can prevent Spider from committing it and opening the next window.
    site.mode, site.window, site.status = "incomplete", window, status
    site.clients.clear()
    site.release.clear()
    journal = folder / f"journal-{window}-{status}"
    stats = folder / "stats"
    stats.write_text("prior")
    cmd = [binary, "crawl", site.url + "/", "--stream", "--depth", "1", "--limit", str(window + 2),
           "--window", str(window), "--https-pool", pool, "--jobs", "1", "--delay-ms", "0",
           "--timeout-ms", "800", "--rolling", "--keep-going", "--retries", "0",
           "--stats", stats, "--journal", journal]
    try:
        result = subprocess.run(cmd, env=environment(CURL_CA_BUNDLE=site.ca),
                                capture_output=True, timeout=15)
    finally:
        site.release.set()
    visits = [p for p, *_ in site.clients]
    urls = [json.loads(row)["url"] for row in result.stdout.splitlines()]
    state = json.loads((journal / "manifest.json").read_bytes())
    prefix = ["/"] + [f"/{i}" for i in range(1, window)]
    if status == 200:
        assert result.returncode == 1 and json.loads(stats.read_bytes())["failures"] == [
            dict(index=window, depth=1, kind="transport", status=0)]
        assert visits == ["/robots.txt", *prefix, f"/{window}", f"/{window + 1}"], visits
        prefix.append(f"/{window + 1}")
    else:
        assert result.returncode == 2 and b"server requested backoff" in result.stderr, (result, visits)
        assert stats.read_text() == "prior" and visits == ["/robots.txt", *prefix, f"/{window}"], visits
        assert state["cursor"] == state["attempts"] == window and not state["queue"][window]["attempted"]
    assert urls == [site.url + path for path in prefix], urls


def broken_helper(mode):
    """Stand in for a worker that writes a broken seventeenth frame."""
    output = sys.stdout.buffer
    children = [f"/{i}" for i in range(1, 18)]
    request("BSP1", ["/robots.txt"], ROBOTS)
    output.write(frame("User-agent: *\nAllow: /\n", b"text/plain"))
    output.flush()
    request("BSP1", ["/"], PAGE)
    output.write(frame("".join(f'<a href="{p}">link</a>' for p in children)))
    output.flush()
    request("BSR1", children, PAGE, jobs=1)
    # A large prefix followed immediately by short frames exercises read-ahead.
    data = frame("x" * LARGE + "!") + frame("<h1>item</h1>") * (len(children) - 2)
    if mode == "truncated":
        data += frame("short")[:-1]
    elif mode in ("truncated-large", "trailing"):
        # End with the last body bytes and any surplus in one short write.
        # A direct read must distinguish a short body from trailing data.
        data += frame("x" * LARGE)
        data = data[:-1] if mode == "truncated-large" else data + b"!"
        boundary = len(data) // 4096 * 4096
        output.write(data[:boundary])
        output.flush()
        data = data[boundary:]
    elif mode == "partial":
        data += FRAME.pack(0, 206, 0, 0, 0, 0, 0)
    elif mode == "oversize":
        data += FRAME.pack(0, 200, 0, 0, 0, 0, PAGE + 1)
    else:
        raise AssertionError(mode)
    output.write(data)
    output.flush()


def bad_suffix(binary, folder):
    helper = folder / "temporary helper"
    for mode in ("truncated", "truncated-large", "trailing", "partial", "oversize"):
        launch = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--broken", mode]
        helper.write_text("#!/bin/sh\nexec " + shlex.join(launch) + "\n")
        helper.chmod(0o700)
        for flags in ([], ["--rolling"]):
            stats = folder / "uncommitted"
            result = subprocess.run(
                [binary, "crawl", ORIGIN + "/", "--stream", "--depth", "1", "--jobs", "1",
                 "--window", "17", "--https-pool", helper, "--limit", "18", "--retries", "0",
                 "--delay-ms", "0", "--stats", stats, *flags],
                check=False, capture_output=True, timeout=30,
            )
            assert result.returncode == 2 and not stats.exists(), (mode, flags, result.stderr)
            if mode in ("truncated-large", "trailing"):
                message = b"trailing HTTPS data" if flags and mode == "trailing" else b"CrawlError.Transport"
                assert message in result.stderr, (mode, flags, result.stderr)
            rows = [json.loads(row) for row in result.stdout.splitlines()]
            urls = [row["url"] for row in rows]
            expected = [ORIGIN + "/"]
            if flags:
                expected.extend(ORIGIN + f"/{i}" for i in range(1, 17))
            assert urls == expected, (mode, flags, urls, result.stderr)
            if flags:
                assert rows[1]["html"] == "x" * LARGE + "!", mode
                assert all(row["html"] == "<h1>item</h1>" for row in rows[2:]), mode


if __name__ == "__main__":
    if sys.argv[1] == "--broken":
        broken_helper(sys.argv[2])
        sys.exit(0)
    binary, pool = [Path(arg).resolve(strict=True) for arg in sys.argv[1:]]
    check_combined_write()
    check_interrupted(pool)
    with origin(True) as site:
        trial(site, binary, pool, [0.002] * 69, window=64, jobs=4, gate=64, extra=("--rolling",))
        trial(site, binary, pool, [0.002] * 17, window=64, jobs=4, extra=("--rolling", "--keep-going"))
        trial(site, binary, pool, [0.002] * 17, window=64, jobs=4, extra=("--rolling", "--state", "unused"), invalid=True)
    with tempfile.TemporaryDirectory() as tmp, tls_server(Pages) as site:
        bad_suffix(binary, Path(tmp))
        site.packed = gzip.compress(b"x" * PAGE, compresslevel=1)
        for mode in ("hold", "redirect", "backoff", "limit"):
            check(binary, pool, Path(tmp), site, mode)
        for mode in ("backoff", "limit"):
            check(binary, pool, Path(tmp), site, mode, window=16)
        for window, status in ((16, 200), (16, 429), (17, 503)):
            check_incomplete(binary, pool, Path(tmp), site, window, status)
    print("Incremental HTTPS output, refill, redirects, backoff and decoded budget passed")
