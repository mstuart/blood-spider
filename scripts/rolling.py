"""Exercise opt-in HTTP rolling refill, ordered commit and fail-closed backpressure."""
import argparse
from contextlib import contextmanager
import gzip
import json
from pathlib import Path
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool.test import Fixture, Server, environment


class Rolling(Fixture):
    def respond(self, site, path):
        headers = []
        status, pause = 200, False
        content_type = "text/html"
        if path == "/robots.txt":
            content_type = "text/plain"
            data = b"User-agent: *\nDisallow: /private\n"
            if site.mode == "delay":
                data += b"Crawl-delay: 0.01\n"
        elif path == "/":
            data = b"<h1>0</h1><a href=/private>blocked</a>" + b"".join(
                f"<a href=/{i}>{i}</a>".encode() for i in range(1, site.count + 1)
            ) + b"<a href=/1#dup>duplicate</a>"
        else:
            data = f"<h1>{path[1:]}</h1>".encode()
            if site.mode == "order":
                if path == "/1":
                    site.overlap = site.gate.wait(3)
                elif path == "/17":
                    site.gate.set()
            elif site.mode == "redirect":
                if path == "/1":
                    status, headers = 302, [("Location", "/private")]
                if path == "/2":
                    status, headers = 302, [("Location", "/4")]
                if path == "/3":
                    status, headers = 302, [("Location", "/target")]
                if path == "/target":
                    data += b"<a href=/child>child</a>"
            elif site.mode == "delay":
                time.sleep(0.03)
            elif site.mode == "budget":
                if path == "/1":
                    site.overlap = site.gate.wait(0.4)
                if path == "/17":
                    site.gate.set()
            elif site.mode == "bytes":
                if path == "/1":
                    site.overlap = site.gate.wait(0.5)
                if path == "/3":
                    site.gate.set()
                if path == "/2":
                    data += b" " * 2000000
            elif site.mode in {"retry", "duplicate"}:
                if path == "/1":
                    site.second.wait(2)
                    time.sleep(0.04)
                    status, pause = 429, True
                    headers = [("Retry-After", "1")]
                    if site.mode == "duplicate":
                        headers *= 2
                elif path == "/2":
                    site.second.set()
                    pause = True
            elif site.mode == "partial":
                if path == "/2":
                    site.second.wait(2)
                    status, pause = 503, True
                    headers = [("Retry-After", "30")]
                elif path == "/3":
                    site.second.set()
                    time.sleep(0.15)
            elif site.mode == "oversize":
                if path == "/1":
                    headers = [("Content-Encoding", "gzip")]
                    data = gzip.compress(b"x" * 2097153)
                else:
                    pause = True
        self.send_response(status)
        for key, value in headers:
            self.send_header(key, value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if pause:
            site.release.wait(5)
        self.wfile.write(data)


@contextmanager
def origin(mode, count):
    with Server(("127.0.0.1", 0), Rolling) as site:
        site.mode, site.count = mode, count
        site.lock, site.clients, site.overlap = threading.Lock(), [], False
        site.gate, site.release, site.second = (threading.Event() for _ in range(3))
        thread = threading.Thread(target=site.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
        thread.start()
        try:
            yield site
        finally:
            site.release.set()
            site.gate.set()
            site.shutdown()
            thread.join()


def check(binary, schedule, mode, count, window=16, jobs=2, keep=False):
    with origin(mode, count) as site:
        url = f"http://127.0.0.1:{site.server_port}/"
        command = [binary, "crawl", url, "--depth", "2", "--stream", schedule,
                   "--jobs", str(jobs), "--window", str(window), "--delay-ms", "0", "--retries", "0",
                   "--css", "h1", "--limit", str(count + 2)]
        if keep:
            command.append("--keep-going")
        run = subprocess.run(command, capture_output=True, timeout=4, env=environment())
        paths = [p for p, *_ in site.clients]
        assert paths[:2] == ["/robots.txt", "/"] and "/private" not in paths, paths
        assert len(set(p for _, p, _ in site.clients)) <= jobs, paths
        values = [json.loads(r)["data"]["value"] for r in run.stdout.splitlines()]
        if mode == "partial":
            assert run.returncode == 2 and values == ["0", "1"] and b"503" in run.stderr, (run, paths)
            assert sorted(paths[2:]) == ["/1", "/2", "/3"], paths
            return
        if mode in {"retry", "duplicate", "oversize"}:
            assert run.returncode == 2 and values == ["0"], (mode, run, paths)
            assert not set(paths[2:]) - {"/1", "/2"}, paths
            if mode == "retry":
                assert b"429" in run.stderr, run
            return
        assert run.returncode == 0, (mode, run.stderr, paths)
        expected = [str(i) for i in range(count + 1)]
        if mode == "redirect":
            expected = ["0", "target", "4", "child"]
        assert values == expected, (mode, values, expected)
        if mode == "order":
            assert site.overlap, paths
        if mode in {"budget", "bytes"}:
            assert site.overlap is False, paths
        if mode == "delay":
            assert len(set(p for _, p, _ in site.clients)) == 1, paths


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--per-worker", action="store_true")
    args = parser.parse_args()
    executable = args.binary.resolve(strict=True)
    flag = "--rolling-per-worker" if args.per_worker else "--rolling"
    check(executable, flag, "order", 72, jobs=4)
    for mode in ("retry", "duplicate", "partial", "oversize"):
        for keep in (False, True):
            check(executable, flag, mode, 6, keep=keep)
    check(executable, flag, "redirect", 4)
    check(executable, flag, "budget", 20, 4)
    check(executable, flag, "bytes", 5, 2)
    check(executable, flag, "delay", 3)
    print("Rolling HTTP ordered refill, backpressure, cancellation and policy passed")
