#!/usr/bin/env python3
"""Run python3 scripts/frontier_https.py ./spider ./spider-pool on loopback."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from https import Origin
from interrupted import InterruptedReply
from pool.test import environment, tls_server


class LimitedOrigin(InterruptedReply, Origin):
    def respond(self, site, path):
        if path == "/busy":
            return self.incomplete(503)
        return super().respond(site, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spider", type=Path)
    parser.add_argument("pool", type=Path)
    parser.add_argument("--baseline", action="store_true", help="expect one helper per lease")
    args = parser.parse_args()
    binary = args.spider.resolve(strict=True)
    pool = args.pool.resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp, tls_server(LimitedOrigin) as first, tls_server(LimitedOrigin) as second:
        # Both origins start due at zero. The scheduler breaks ties by origin.
        a, b = sorted((first, second), key=lambda site: site.url)
        for site in (a, b):
            site.policy = b"User-agent: *\nDisallow: /blocked\n"
            site.compress = False
        ca = Path(tmp, "roots.pem")
        ca.write_bytes(Path(a.ca).read_bytes() + Path(b.ca).read_bytes())
        starts = Path(tmp, "starts")
        wrapper = Path(tmp, "pool")
        wrapper.write_text("""#!/bin/sh
while read -r pid; do
    if kill -0 "$pid" 2>/dev/null; then exit 1; fi
done < "$STARTS"
echo $$ >> "$STARTS"
exec "$POOL"
""")
        wrapper.chmod(0o700)
        env = environment(PATH=tmp, CURL_CA_BUNDLE=str(ca), STARTS=str(starts), POOL=str(pool))

        def check(name, visits, expected, *flags, pending=0):
            starts.write_text("")
            a.clients.clear()
            b.clients.clear()

            def run(action, *options, data="", code=0):
                proc = subprocess.run([binary, "frontier", action, name, *options], cwd=tmp, env=env,
                                      input=data, text=True, capture_output=True, timeout=12)
                assert proc.returncode == code, (name, action, proc.returncode, proc.stdout, proc.stderr)
                return proc.stdout

            run("enqueue", data="".join(site.url + path + "\n" for site, path in visits))
            done = visits[:len(visits) - pending]
            failures = sum(path in ("/blocked", "/busy") for _, path in done)
            report = run("work", "--jobs", "1", "--delay-ms", "0", "--retries", "0",
                         "--https-pool", wrapper, *flags, code=int(bool(failures)))
            assert json.loads(report) == dict(processed=len(done), failed=failures), report
            rows = [json.loads(line) for line in run("export").splitlines()]
            assert len(rows) == len(done), rows
            for i, (site, path) in enumerate(done, 1):
                row = rows[i - 1]
                assert (row["id"], row["url"]) == (i, site.url + path), row
                if path == "/blocked":
                    assert row["error"] == "CrawlError.Robots" and not row["values"], row
                elif path == "/busy":
                    assert row["status"] == 503 and not row["values"], row
                    # A fresh process must see the persisted 30-second cooldown.
                    assert json.loads(run("claim")) is None
                    assert json.loads(run("status"))["pending"] == 1
                else:
                    assert row["status"] == 200 and not row["error"] and row["values"] == [path], row
            pids = starts.read_text().splitlines()
            for pid in pids:
                try:
                    os.kill(int(pid), 0)
                except ProcessLookupError:
                    continue
                raise AssertionError(f"helper {pid} still running")
            sockets = sum(len({peer for _, peer, _ in site.clients}) for site in (a, b))
            print(f"{name}  rows={len(rows)}  helpers={len(pids)}  connections={sockets}")
            assert len(pids) == sockets == (len(done) if args.baseline else expected)

        check("same", [(a, f"/p{i}") for i in range(5)], 1, "--limit", "4", pending=1)
        assert [p for p, _, _ in a.clients] == [p for i in range(4) for p in ("/robots.txt", f"/p{i}")]

        check("switch", [(a, "/a"), (a, "/b"), (a, "/c"), (b, "/d")], 3, "--robots-ttl-ms", "30000")
        assert [p for p, _, _ in a.clients] == ["/robots.txt", "/a", "/b", "/c"]
        assert [p for p, _, _ in b.clients] == ["/robots.txt", "/d"]
        assert a.clients[1][1] != a.clients[2][1]  # Returning to A opens a new connection.

        check("denial", [(a, "/a"), (a, "/blocked"), (a, "/b")], 2)
        assert [p for p, _, _ in a.clients] == ["/robots.txt", "/a", "/robots.txt", "/robots.txt", "/b"]
        assert a.clients[2][1] != a.clients[3][1]  # A failed visit ends the session.

        if not args.baseline:
            check("cooldown", [(a, "/busy"), (a, "/later")], 1, "--limit", "1", pending=1)
            assert [p for p, _, _ in a.clients] == ["/robots.txt", "/busy"]


if __name__ == "__main__":
    main()
