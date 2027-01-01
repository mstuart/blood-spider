"""Linux rolling body handoff. Run with ./spider ./spider-pool [OLD_SPIDER OLD_POOL]."""

import gzip
import json
import os
from pathlib import Path
import random
import shlex
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from compact_frames import FRAME, ORIGIN, PAGE, ROBOTS, frame, handoff, request
from pool.test import Fixture, environment, tls_server

CHILDREN = [f"/{i}" for i in range(1, 19)]
INDEX = "".join(f'<a href="{path}">next</a>' for path in CHILDREN)


def body(path):
    if path == "/":
        return INDEX
    # The last two children reuse slots 0 and 1 with different bytes.
    size = {"/1": 65536, "/2": 65535, "/17": 65537, "/18": 65536}.get(path, 70000)
    return path.ljust(size - len(path), "x") + path


def command(binary, pool, url, stats, window, jobs):
    return [binary, "crawl", url + "/", "--https-pool", pool, "--rolling", "--stream",
            "--depth", "1", "--limit", "19", "--window", str(window), "--jobs", str(jobs),
            "--delay-ms", "0", "--retries", "0", "--stats", stats]


def check_rows(rows, origin, paths):
    assert [row["url"] for row in rows] == [origin + p for p in paths]
    for row, path in zip(rows, paths):
        assert row["status"] == 200 and row["html"] == body(path), path


def worker(mode):
    """Assert the protocol itself, even when pipe and shared results are identical."""
    def send(data):
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()

    request("BSP1", ["/robots.txt"], ROBOTS)
    fd = os.memfd_create("spider-bsm1" if mode == "legacy" else "spider-bsm2")
    if fd != 3:
        os.dup2(fd, 3)
        os.close(fd)
    os.ftruncate(3, PAGE * 16 - int(mode == "short"))
    send(frame("User-agent: *\nAllow: /\n", b"text/plain"))
    if mode == "short":
        request("BSP1", ["/"], PAGE)
    else:
        request("BSM1", ["/"], PAGE, jobs=1)
    send(frame(INDEX))

    width = 17 if mode == "wide" else 16
    for start in range(0, len(CHILDREN), width):
        paths = CHILDREN[start:start + width]
        if mode == "wide":
            protocol = "BSR1" if start == 0 else "BSP1"
        else:
            protocol = "BSI1" if mode in ("legacy", "short") else "BSM2"
        request(protocol, paths, PAGE, jobs=None if protocol == "BSP1" else min(4, len(paths)))
        packets = [frame(body(p)) for p in paths]
        if protocol == "BSM2":
            # A large decoded body with a short wire representation stays inline.
            if start == 0:
                data = gzip.compress(body(paths[-2]).encode())
                assert len(data) < 65536
                packets[-2] = FRAME.pack(0, 200, 9, 0, 0, 4, len(data)) + b"text/htmlgzip" + data
            packets = handoff(packets, 3)
        if mode == "truncated":
            # The offer was valid at negotiation. A short read of slot 15
            # must fail the window, preserving exactly the preceding rows.
            os.ftruncate(3, PAGE * 15 + len(body(paths[-1])) - 1)
            send(b"".join(packets))
            return
        send(b"".join(packets))


def check_protocol(binary, folder):
    helper, stats = folder / "worker", folder / "stats"
    for mode in ("shared", "legacy", "short", "wide", "truncated"):
        launch = [sys.executable, "-IB", str(Path(__file__).resolve()), "--worker", mode]
        helper.write_text("#!/bin/sh\nexec " + shlex.join(launch) + "\n")
        helper.chmod(0o700)
        stats.write_text("prior")
        cmd = command(binary, helper, ORIGIN, stats, 17 if mode == "wide" else 16, 4)
        proc = subprocess.run(cmd, capture_output=True, timeout=15)
        paths = ["/", *CHILDREN]
        if mode == "truncated":
            assert proc.returncode == 2 and b"CrawlError.Transport" in proc.stderr, proc.stderr
            assert stats.read_text() == "prior"
            paths = paths[:16]
        else:
            assert proc.returncode == 0, (mode, proc.stderr)
        check_rows([json.loads(row) for row in proc.stdout.splitlines()], ORIGIN, paths)


class Pages(Fixture):
    def respond(self, site, path):
        data = body(path).encode()
        status, headers = 200, {}
        if path == "/robots.txt":
            data = b"User-agent: *\nDisallow: /blocked\n"
        elif site.mode == "hold":
            if path == "/1":
                site.overlap = site.second.wait(5)
            elif path == "/16":
                site.early = site.release.wait(5)
        elif site.mode == "redirect" and path in ("/3", "/5", "/9"):
            headers["Location"] = {"/3": "/other", "/5": "/blocked", "/9": "/15"}[path]
            status = 302
        elif site.mode == "backoff" and path == "/3":
            headers["Retry-After"] = "10"
            status = 429
        elif site.mode == "limit" and path == "/16":
            # A shared wire body that expands past the per-page limit.
            data = gzip.compress(random.Random(1).randbytes(70000).ljust(PAGE + 1, b"x"))
            assert 65536 <= len(data) < PAGE
            headers["Content-Encoding"] = "gzip"
        self.send_response(status)
        self.send_header("Content-Type", "text/html")
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        if path == "/2":
            site.second.set()


def check_loopback(site, binary, pool, folder, setting, mode="hold"):
    site.mode, site.overlap, site.early = mode, False, False
    site.clients.clear()
    site.release.clear()
    site.second.clear()
    stats = folder / "stats"
    stats.write_text("prior")
    env = environment(CURL_CA_BUNDLE=site.ca)
    if setting is None:
        env.pop("SPIDER_POOL_MEMFD", None)
    else:
        env["SPIDER_POOL_MEMFD"] = setting
    cmd = command(binary, pool, site.url, stats, 16, 2 if mode == "hold" else 1)
    rows = []
    with subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        timer = threading.Timer(20, proc.kill)
        timer.start()
        try:
            for row in proc.stdout:
                rows.append(json.loads(row))
                if len(rows) == 16:  # Seed and all children before the held response.
                    site.release.set()
            err = proc.stderr.read()
            proc.wait()
        finally:
            site.release.set()
            timer.cancel()
            if proc.poll() is None:
                proc.kill()

    visits = [p for p, *_ in site.clients]
    paths = ["/", *CHILDREN]
    expected = ["/robots.txt", *paths]
    if mode in ("backoff", "limit"):
        assert proc.returncode == 2 and stats.read_text() == "prior", (mode, err)
        if mode == "limit":
            assert b"CrawlError.Limit" in err, err
            paths, expected = paths[:16], expected[:18]
        else:
            paths, expected = paths[:3], expected[:5]
    else:
        assert proc.returncode == 0, (setting, err, visits)
        if mode == "redirect":
            expected.insert(expected.index("/17"), "/other")
            paths[3] = "/other"
            paths.remove("/5")
            paths.remove("/9")
        else:
            assert site.overlap and site.early, (setting, visits)
            visits, expected = sorted(visits), sorted(expected)
        assert json.loads(stats.read_bytes())["succeeded"] == len(paths)
    # A fallback must never replay any GET, including robots or the seed.
    assert visits == expected, (setting, mode, visits)
    check_rows(rows, site.url, paths)


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        worker(sys.argv[2])
    else:
        binary, pool, *old = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
        with tempfile.TemporaryDirectory() as tmp, tls_server(Pages) as site:
            folder = Path(tmp)
            check_protocol(binary, folder)
            for setting in (None, "1", "2"):
                check_loopback(site, binary, pool, folder, setting)
            for mode in ("redirect", "backoff", "limit"):
                check_loopback(site, binary, pool, folder, "2", mode)
            if old:
                old_binary, old_pool = old
                check_loopback(site, binary, old_pool, folder, "2")
                check_loopback(site, old_binary, pool, folder, "2")
        print("Rolling HTTPS store negotiation, ordered prefix, fallback and limits passed")
