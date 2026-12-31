"""Optional Linux stress check for HTTP rolling refill. No external requests.

Run "python3 -I -B scripts/rolling_stress.py ./spider". The child uses one
eligible CPU with BLOOD_THREADS=1 or 2 and up to 16 jobs. Keep all responses
partially open, send early Retry-After in different slots, stop reading stdout,
and check ordered rows and stats on success and on fatal failures. Assertions
check progress and bounds, not throughput. The server runs in the parent.
"""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool.test import Fixture, Server, environment

COUNT = 128
PIPE = 4096


def constrain():
    if not sys.platform.startswith("linux") or sys.version_info < (3, 10):
        return None
    taskset = shutil.which("taskset")
    if not taskset or not hasattr(os, "sched_getaffinity"):
        return None
    try:
        import fcntl

        cpu = min(os.sched_getaffinity(0))
        read, write = os.pipe()
        try:
            if fcntl.fcntl(write, fcntl.F_SETPIPE_SZ, PIPE) != PIPE:
                return None
        finally:
            os.close(read)
            os.close(write)
        prefix = [taskset, "-c", str(cpu)]
        probe = subprocess.run(
            [*prefix, sys.executable, "-I", "-B", "-c", "pass"],
            capture_output=True, timeout=5,
        )
        return prefix if probe.returncode == 0 else None
    except (AttributeError, ImportError, OSError, ValueError, subprocess.TimeoutExpired):
        return None


class Stress(Fixture):
    def respond(self, site, path):
        headers = []
        status = 200
        if path == "/robots.txt":
            data = b"User-agent: *\nDisallow: /private\n"
        elif path == "/":
            links = (f"<a href=/{i}>{i}</a>" for i in range(1, COUNT + 1))
            data = ("<h1>0</h1>" + "".join(links)).encode()
        else:
            with site.lock:
                site.started += 1
                if site.started == site.jobs:
                    site.full.set()
            data = f"<h1>{path[1:]}</h1>".encode()
            if site.mode in {"first", "last", "timeout", "writer"}:
                site.full.wait(3)
            if (site.mode == "first" and path == "/1") or (
                site.mode == "last" and path == f"/{site.jobs}"
            ):
                status = 429
                headers = [("Retry-After", "60")]
            elif site.mode == "redirect" and path == "/1":
                status = 302
                headers = [("Location", "/target")]
            elif site.mode == "writer":
                if path == "/1":
                    data = b"<h1>" + b"x" * 6000 + b"</h1>"
                else:
                    site.others.wait(8)
        self.send_response(status)
        kind = "text/plain" if path == "/robots.txt" else "text/html"
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        if path not in {"/robots.txt", "/"} and site.mode in {"first", "last", "timeout"}:
            self.wfile.write(data[:1])
            self.wfile.flush()
            site.release.wait(12)
            data = data[1:]
        self.wfile.write(data)
        if site.mode == "writer" and path == "/1":
            site.written.set()


def check(prefix, binary, schedule, threads, mode, jobs):
    with Server(("127.0.0.1", 0), Stress) as site, tempfile.TemporaryDirectory() as tmp:
        site.mode, site.jobs, site.started = mode, jobs, 0
        site.lock, site.clients = threading.Lock(), []
        site.full, site.release = threading.Event(), threading.Event()
        site.others, site.written = threading.Event(), threading.Event()
        stats = Path(tmp) / "stats.json"
        stats.write_text("unchanged")
        timeout = 1500 if mode == "timeout" else 15000
        command = [
            *prefix, binary, "crawl", f"http://127.0.0.1:{site.server_port}/",
            "--stream", schedule, "--css", "h1", "--depth", "1", "--limit", str(COUNT + 1),
            "--jobs", str(jobs), "--window", str(jobs), "--retries", "0", "--delay-ms", "0",
            "--timeout-ms", str(timeout), "--stats", str(stats),
        ]
        thread = threading.Thread(target=site.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        try:
            with subprocess.Popen(
                command, pipesize=PIPE, env=environment(BLOOD_THREADS=str(threads)),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            ) as process:
                try:
                    if mode == "writer":
                        # The first child alone exceeds the pipe. Once its writer
                        # blocks, let the other workers finish and check admission.
                        assert site.written.wait(4), "first child did not return"
                        time.sleep(.1)
                        site.others.set()
                        time.sleep(.25)
                        assert process.poll() is None and site.started == jobs, site.started
                        process.stdout.close()
                        process.wait(timeout=4)
                        assert b"cannot write to stdout" in process.stderr.read()
                    else:
                        out, err = process.communicate(timeout=8)
                        values = [json.loads(line)["data"]["value"] for line in out.splitlines()]
                        if mode in {"fast", "redirect"}:
                            expected = [str(i) for i in range(COUNT + 1)]
                            if mode == "redirect":
                                expected[1] = "target"
                            assert process.returncode == 0 and values == expected, (mode, err, values)
                            report = json.loads(stats.read_text())
                            assert report["attempted"] == report["succeeded"] == len(expected), report
                            assert report["pending"] == report["failed"] == 0, report
                            assert site.started == COUNT + int(mode == "redirect"), site.started
                            return
                        assert values == ["0"], values
                        assert (b"Timeout" if mode == "timeout" else b"429") in err, err
                    assert site.full.is_set() and site.started == jobs, (mode, site.started)
                    assert process.returncode == 2 and stats.read_text() == "unchanged", mode
                finally:
                    if process.poll() is None:
                        process.kill()
        finally:
            site.release.set()
            site.others.set()
            site.shutdown()
            thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spider", type=Path)
    parser.add_argument("--per-worker", action="store_true")
    args = parser.parse_args()
    flag = "--rolling-per-worker" if args.per_worker else "--rolling"
    affinity = constrain()
    if not affinity:
        print("SKIP rolling stress requires Linux, Python 3.10+, taskset and a 4 KiB pipe")
        raise SystemExit(0)
    executable = args.spider.resolve(strict=True)
    for width in (1, 2):
        for scenario in ("first", "last", "timeout", "fast", "redirect", "writer"):
            check(affinity, executable, flag, width, scenario, 16)
    for scenario in ("fast", "redirect", "first"):
        check(affinity, executable, flag, 1, scenario, 1)
    print("Rolling HTTP stress passed on one CPU with 1 and 16 request slots")
