"""Check rolling HTTP across depths, body limits and mixed-state cancellation.

Run against either build with python3 -I -B scripts/rolling_workers.py ./spider.
Add --require-reuse to fail if a chain opens more connections than its peak
request width, including the connection used for robots.txt.
All servers listen on IPv4 loopback. No throughput or latency target is scored.
"""

import argparse
from collections import Counter
from contextlib import contextmanager
import gzip
import json
from pathlib import Path
import subprocess
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool.test import Fixture, PAGE, Server, environment


def links(paths):
    return "".join(f'<a href="{path}">next</a>' for path in paths).encode()


def wave(name):
    return [f"/{name}/{i}" for i in range(4)]


class Workers(Fixture):
    def sized(self, data, status=200, target=None):
        self.send_response(status)
        self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(data)))
        if target:
            self.send_header("Location", target)
        self.end_headers()
        self.wfile.write(data)

    def chunks(self, data, compressed=False):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Transfer-Encoding", "chunked")
        if compressed:
            self.send_header("Content-Encoding", "gzip")
            data = gzip.compress(data, mtime=0)
        self.end_headers()
        for start in range(0, len(data), 65537):
            part = data[start:start + 65537]
            self.wfile.write(f"{len(part):x}\r\n".encode() + part + b"\r\n")
        self.wfile.write(b"0\r\n\r\n")

    def respond(self, site, path):
        if path == "/robots.txt":
            return self.sized(b"User-agent: *\nDisallow: /blocked\n")
        body = f"<h1>{path}</h1>".encode()
        if site.mode == "trap":
            return self.sized(body)
        if site.mode == "chain":
            if path not in site.steps:
                return self.sized(b"", 404)
            barrier, children = site.steps[path]
            # Force every sibling to be active at once, even with cheap replies.
            try:
                barrier.wait()
            except threading.BrokenBarrierError:
                return self.sized(b"", 500)
            return self.sized(body + links(children))
        if site.mode == "graph":
            if path == "/":
                return self.sized(body + links([*wave("first"), site.trap, "/blocked"]))
            if path == "/bridge":
                return self.sized(body + links(wave("last")))
            if path in wave("first") + wave("last"):
                # Require four active requests before answering in each wide depth.
                # Reusing the same sockets also exercises the narrow depth between.
                try:
                    site.barrier.wait()
                except threading.BrokenBarrierError:
                    return self.sized(b"", 500)
            if path == "/first/0":
                return self.sized(body + links(["/bridge"]))
            if path == "/first/1":
                return self.sized(b"", 302, site.trap)
            if path == "/first/2":
                return self.sized(b"", 302, "/blocked")
            if path == "/last/1":
                return self.chunks(body.rjust(PAGE))
            if path == "/last/2":
                return self.chunks(body, compressed=True)
            return self.sized(body)

        # At the second depth let one sibling wait for headers and another
        # stall mid-chunk. Neither may delay a fatal error or admit /extra.
        if path == "/":
            return self.sized(body + links(["/fan"]))
        if path == "/fan":
            return self.sized(body + links(["/fatal", "/head", "/chunk", "/extra"]))
        if path == "/fatal":
            if not site.head.wait(5) or not site.chunk.wait(5):
                return self.sized(b"", 504)
            if site.mode == "status":
                # Transport succeeds. Only the ordered commit rejects the status.
                return self.sized(body, 500)
            return self.chunks(body.rjust(PAGE + 1))
        if path == "/head":
            site.head.set()
            site.release.wait(15)
        if path == "/chunk":
            self.wfile.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nx")
            site.chunk.set()
            site.release.wait(15)
            return
        self.sized(body)


@contextmanager
def origin(mode):
    with Server(("127.0.0.1", 0), Workers) as site:
        site.mode, site.clients, site.lock = mode, [], threading.Lock()
        site.url = f"http://127.0.0.1:{site.server_port}"
        site.barrier = threading.Barrier(4, timeout=5)
        site.head, site.chunk, site.release = (threading.Event() for _ in range(3))
        thread = threading.Thread(target=site.serve_forever, args=(.01,), daemon=True)
        thread.start()
        try:
            yield site
        finally:
            site.release.set()
            site.barrier.abort()
            site.shutdown()
            thread.join()


def run(binary, schedule, site, jobs, expected, error=None):
    command = [binary, "crawl", site.url + "/", "--stream", schedule, "--css", "h1",
               "--jobs", str(jobs), "--window", str(jobs), "--depth", "12", "--limit", "32",
               "--delay-ms", "0", "--retries", "0", "--timeout-ms", "20000"]
    reply = subprocess.run(command, capture_output=True, env=environment(), timeout=8)
    assert reply.returncode == (2 if error else 0), (site.mode, reply.stderr)
    if error:
        assert error in reply.stderr, reply.stderr
    rows = [json.loads(line) for line in reply.stdout.splitlines()]
    assert [(r["source"], r["data"]["value"], r["ok"]) for r in rows] == [
        (site.url + path, path, True) for path in expected
    ], (site.mode, rows)
    paths = [path for path, _, _ in site.clients]
    assert paths[:2] == ["/robots.txt", "/"], paths
    peers = {peer for _, peer, _ in site.clients}
    assert len(peers) <= jobs, peers
    return paths, peers


def check_chain(binary, schedule, widths):
    levels = [["/"]] + [
        [f"/{depth}/{i}" for i in range(width)] for depth, width in enumerate(widths, 1)
    ]
    with origin("chain") as site:
        site.steps = {}
        for depth, level in enumerate(levels):
            barrier = threading.Barrier(len(level), timeout=5)
            children = levels[depth + 1].copy() if depth < len(widths) else []
            if depth in (0, 4, 8):
                children.insert(0, f"/blocked/{depth}")
            for i, path in enumerate(level):
                site.steps[path] = (barrier, [] if i else children)
        paths, peers = run(binary, schedule, site, 16, list(site.steps))
        # Exact depth membership also excludes disallowed URLs and repeat GETs.
        pos = 1  # robots.txt
        for level in levels:
            end = pos + len(level)
            assert sorted(paths[pos:end]) == level, paths
            assert len({peer for _, peer, _ in site.clients[pos:end]}) == len(level)
            pos = end
        assert len(paths) == pos, paths
        print(f"Peak width {max(widths)} used {len(peers)} connection(s) across 12 depths with 16 jobs")
        return len(peers)


def check(binary, schedule, require_reuse=False):
    surplus = []
    for widths in ([1] * 12, [2, 1] * 6, [2, 1, 3] * 4):
        count = check_chain(binary, schedule, widths)
        if count > max(widths):
            surplus.append(f"width {max(widths)} used {count}")
    if require_reuse and surplus:
        raise SystemExit("Too many persistent connections: " + ", ".join(surplus))
    with origin("trap") as trap, origin("graph") as site:
        site.trap = trap.url + "/elsewhere"
        paths, peers = run(binary, schedule, site, 4, ["/", "/first/0", "/first/3", "/bridge", *wave("last")])
        assert not trap.clients and len(paths) == 11, (trap.clients, paths)
        assert sorted(paths[2:6]) == wave("first") and paths[6] == "/bridge", paths
        assert sorted(paths[7:]) == wave("last"), paths
        assert len(peers) == 4
        for name in ("first", "last"):
            assert {peer for path, peer, _ in site.clients if path in wave(name)} == peers
    for mode, error in [("status", b"500"), ("overflow", b"Limit")]:
        with origin(mode) as site:
            paths, _ = run(binary, schedule, site, 3, ["/", "/fan"], error)
            assert paths[:3] == ["/robots.txt", "/", "/fan"], paths
            assert Counter(paths[3:]) == Counter(["/fatal", "/head", "/chunk"]), paths
            assert site.head.is_set() and site.chunk.is_set()
    print("Rolling chain, origin, chunk limit and mixed-state cancellation checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--require-reuse", action="store_true",
                        help="limit distinct connections to each chain's maximum request width")
    parser.add_argument("--per-worker", action="store_true")
    args = parser.parse_args()
    flag = "--rolling-per-worker" if args.per_worker else "--rolling"
    check(args.binary.resolve(strict=True), flag, args.require_reuse)
