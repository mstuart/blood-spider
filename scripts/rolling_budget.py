"""Check rolling HTTPS wire limits and distinguish a lost helper on loopback."""

import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from benchmarks.small_rolling import run_small as sample
from compact_frames import FRAME, ORIGIN, PAGE, ROBOTS, frame, request
from pool.test import environment, request as batch, tls_server


def check_probe(binary, helper):
    # Reuse the benchmark's byte and request checks. Require the current
    # diagnostic even though archived reports allow either outcome.
    size = sample.SIZES["1.8 MiB"]
    slot = ("probe", 0, "rolling64")
    with tls_server(sample.Handler) as site:
        site.bodies = sample.fixture(size, sample.CHILDREN + 1)
        row = sample.trial(site, slot, {"spider": binary, "pool": helper},
                           environment(CURL_CA_BUNDLE=site.ca, SPIDER_POOL_MEMFD="0"))
        sample.check_row(row, site.url, size, slot)
        assert row["error"] == "spider: crawl failed (CrawlError.Limit)", row


def check_blocked_prefix(helper):
    # Keep the first response open. The other slot consumes exactly 32 MiB,
    # then one more byte. No body may pass the unfinished first response.
    with tls_server() as site:
        paths = ["/barrier"] + [f"/sized/{PAGE}"] * 16 + ["/chunked/1"]
        data = batch([site.url + "/robots.txt"], limit=ROBOTS)
        data += batch([site.url + p for p in paths + ["/forbidden"]], jobs=2)
        try:
            proc = subprocess.run([helper], input=data, env=environment(CURL_CA_BUNDLE=site.ca),
                                  capture_output=True, timeout=5)
        finally:
            site.release.set()
        assert proc.returncode == 1 and not proc.stderr, proc.stderr
        assert proc.stdout == frame("/robots.txt", b"") + FRAME.pack(3, 0, 0, 0, 0, 0, 0)
        assert sorted(p for p, *_ in site.clients) == sorted(["/robots.txt", *paths])

        # Per-page and metadata errors retain the old queued abort behavior.
        for path in (f"/sized/{PAGE + 1}", "/duplicate/0"):
            site.clients.clear()
            data = batch([site.url + path] + [site.url + "/forbidden"] * 16, jobs=1)
            proc = subprocess.run([helper], input=data, env=environment(CURL_CA_BUNDLE=site.ca),
                                  capture_output=True, timeout=5)
            assert proc.returncode == 1 and proc.stdout == proc.stderr == b"", path
            assert [p for p, *_ in site.clients] == [path]


def broken_helper(mode):
    output = sys.stdout.buffer
    request("BSP1", ["/robots.txt"], ROBOTS)
    output.write(frame("User-agent: *\nAllow: /\n", b"text/plain"))
    output.flush()
    children = [f"/{i}" for i in range(1, 19)]
    request("BSP1", ["/"], PAGE)
    output.write(frame("".join(f'<a href="{p}">next</a>' for p in children)))
    output.flush()
    request("BSR1", children, PAGE, jobs=1)
    suffix = {
        "disconnect": b"",
        "truncated": FRAME.pack(3, 0, 0, 0, 0, 0, 0)[:-1],
        "bad-status": FRAME.pack(3, 200, 0, 0, 0, 0, 0),
        "bad-length": FRAME.pack(3, 0, 0, 0, 0, 0, 1) + b"x",
        "unknown": FRAME.pack(6, 0, 0, 0, 0, 0, 0),
    }
    output.write(frame("first") + suffix[mode])
    output.flush()


def check_disconnects(binary):
    with tempfile.TemporaryDirectory() as tmp:
        helper = Path(tmp) / "broken"
        for mode in ("disconnect", "truncated", "bad-status", "bad-length", "unknown"):
            cmd = [sys.executable, "-IBS", str(Path(__file__).resolve()), "--broken", mode]
            helper.write_text("#!/bin/sh\nexec " + shlex.join(cmd) + "\n")
            helper.chmod(0o700)
            run = subprocess.run(
                [binary, "crawl", ORIGIN + "/", "--https-pool", helper, "--stream", "--rolling",
                 "--depth", "1", "--window", "18", "--limit", "19", "--jobs", "1",
                 "--delay-ms", "0", "--retries", "0"], capture_output=True, timeout=15)
            assert run.returncode == 2 and b"CrawlError.Transport" in run.stderr, (mode, run)
            assert [json.loads(r)["url"] for r in run.stdout.splitlines()] == [ORIGIN + "/", ORIGIN + "/1"]


if __name__ == "__main__":
    if sys.argv[1] == "--broken":
        broken_helper(sys.argv[2])
    else:
        binary, helper = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
        check_probe(binary, helper)
        check_blocked_prefix(helper)
        check_disconnects(binary)
        print("HTTPS wire limit, ordered prefix and helper disconnect checks passed")
