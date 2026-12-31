#!/usr/bin/env python3
"""Exercise job scheduling and session boundaries on two loopback ports."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append((self.path, self.headers.get("Cookie")))

        def send(body, code=200, cookie=False):
            self.send_response(code)
            self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
            if cookie:
                self.send_header("Set-Cookie", "color=blue; Path=/")
            self.end_headers()
            self.wfile.write(body.encode())

        if self.path == "/robots.txt":
            send("User-agent: *\nDisallow: /blocked\n")
        elif self.path == "/first":
            if len(self.server.calls) == 2:
                return send("Retry", 503)
            send(f"""<article><b>A</b><i>yes</i></article>
                <article><b>B</b><i>no</i></article>
                <a href=/ignored>Ignored</a><a rel=next href=/next data-url=/more>More</a>
                <a rel=next href=/blocked>Blocked</a>
                <a rel=next href={self.server.other}/trap>Other</a>""", cookie=True)
        elif self.path == "/next":
            send("<article><b>B</b><i>yes</i></article>")
        elif self.path == "/more":
            send("<article><b>C</b><i>yes</i></article>")
        elif self.path == "/second":
            send("<p>A</p><p>D</p>")
        elif self.path == "/bad":
            send("<article><b>Z</b></article>")
        else:
            send("Unexpected", 404)


def main(binary):
    exe = Path(binary).resolve(strict=True)
    with tempfile.TemporaryDirectory() as folder, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as a, \
            ThreadingHTTPServer(("127.0.0.1", 0), Handler) as b:
        left, right = [f"http://127.0.0.1:{s.server_port}" for s in (a, b)]
        a.other = right
        for server in (a, b):
            server.calls = []
            threading.Thread(target=server.serve_forever, daemon=True).start()

        def run(code=0):
            Path(folder, "plan.json").write_text(json.dumps(plan))
            result = subprocess.run([exe, "run", "plan.json"], cwd=folder, timeout=20,
                                    text=True, capture_output=True)
            assert result.returncode == code, result
            if code == 2:
                assert not result.stdout and not a.calls and not b.calls, result
                return
            return [json.loads(line) for line in result.stdout.splitlines()], json.loads(result.stderr)

        first = dict(url=left + "/first", session="reader", priority=9, delay_ms=0, retries=1,
                     auto_throttle=True, follow="a[rel=next]", keep=dict(field="live", equals="yes"))
        second = dict(url=right + "/second", delay_ms=0, retries=0,
                      schema=dict(rows="p", key="id", fields=[dict(name="id", css=":scope")]))
        plan = dict(schema=dict(rows="article", key="id", fields=[
                        dict(name="id", css="b"), dict(name="live", css="i")]),
                    sessions=[dict(name="reader", origin=left, cookies="reader.jar")],
                    deduplicate=True, seeds=[second, first, dict(url=left + "/more", delay_ms=0,
                                                              session="reader", priority=1)])
        # Reject the whole plan before scheduling even the valid seeds.
        for name in ("", "bad name", "1href", "x" * 129, 1):
            first["follow_attr"] = name
            run(2)
        del first["follow_attr"]
        second["follow_attr"] = "data-url"
        run(2)
        del second["follow_attr"]
        second["session"] = "reader"
        run(2)
        del second["session"]
        plan["sessions"].append(dict(name="other", origin=right, cookies="./reader.jar"))
        run(2)
        plan["sessions"].pop()
        rows, summary = run()
        assert all(row["ok"] for row in rows)
        assert [row["data"]["id"] for row in rows] == ["A", "B", "C", "D"], rows
        assert summary == dict(seeds=3, pages=4, emitted=4, rejected=0, filtered=1, duplicates=1), summary
        assert a.calls == [("/robots.txt", None), ("/first", None), ("/first", None),
                           ("/next", "color=blue"), ("/robots.txt", None), ("/more", "color=blue")], a.calls
        assert b.calls == [("/robots.txt", None), ("/second", None)], b.calls
        # The same selector now uses data-url, even when href is present.
        a.calls.clear()
        b.calls.clear()
        plan["seeds"] = [dict(first, follow_attr="DATA-URL")]
        rows, summary = run()
        assert [row["data"]["id"] for row in rows] == ["A", "C"], rows
        assert summary["pages"] == 2 and summary["filtered"] == 1
        assert [path for path, _ in a.calls] == ["/robots.txt", "/first", "/first", "/more"], a.calls
        assert not b.calls
        plan["seeds"] = [dict(url=left + "/bad", delay_ms=0)]
        rows, summary = run(1)
        assert not rows and summary["rejected"] == 1
        for server in (a, b):
            server.shutdown()
    print("job runner checks passed")


if __name__ == "__main__":
    main(sys.argv[1])
