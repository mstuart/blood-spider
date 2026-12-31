"""Compare fixed and rolling reader output, exit codes, and crawl stats on loopback."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from window import Fixture, origin


class Pages(Fixture):
    def respond(self, site, path):
        status = 200
        if path == "/robots.txt":
            data = "User-agent: *\nDisallow: /blocked\n"
        elif path == "/empty":
            data = '<a href="/last"></a>'
        elif path == "/last" and site.mode == "limit":
            data = "<div>" * 150 + "too deep" + "</div>" * 150
        elif path == "/redirect":
            status, data = 302, ""
        else:
            if path == "/first":
                # Deliver the second response first without relying on sleep times.
                site.overlap = site.last.wait(5)
            data = f"""<main><article><h1>Ferry timetable {path}</h1>
                <div class="filters"><a href="/blocked">Sort by price</a></div>
                <p>The evening ferry leaves West Pier at nine on Friday nights.</p>
                <p>Tickets for the new crossing go on sale next Monday.</p>
                </article></main>"""
            if path == "/":
                data += ''.join(f'<a href="/{name}"></a>' for name in
                                ("first", "empty", "redirect", "after"))
            if site.mode == "review" and path == "/first":
                data += '<script type="application/ld+json">{</script>'
            elif site.mode != "none":
                item = {"@type": "Product", "name": f"Ticket {path}"}
                data += f'<script type="application/ld+json">{json.dumps(item)}</script>'
        body = data.encode()
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/target")
        self.send_header("Content-Type", "text/plain" if path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if path == "/empty":
            site.last.set()


def check(site, binary, pool, stats, flags, mode="ok"):
    site.mode = mode
    cmd = [binary, "crawl", site.url + "/", "--stream", "--depth", "2", "--limit", "8",
           "--jobs", "2", "--window", "17" if pool else "4", "--delay-ms", "0",
           "--retries", "0", "--stats", stats, *flags]
    schedules = [[], ["--rolling"]]
    if pool:
        cmd += ["--https-pool", pool]
    else:
        schedules.append(["--rolling-per-worker"])
    for schedule in schedules:
        site.overlap = False
        site.last.clear()
        site.clients = []
        stats.write_text("prior")
        run = subprocess.run(cmd + schedule, env=site.env, capture_output=True, timeout=15)
        code = 2 if mode == "limit" else int(mode != "ok")
        assert run.returncode == code, (run.args, run.returncode, run.stderr[:200])
        paths = [path for path, *_ in site.clients]
        assert site.overlap, paths
        expected = ["/", "/first", "/empty", "/target", "/after", "/last"]
        assert sorted(paths) == sorted(["/robots.txt", "/redirect", *expected]), paths
        if mode == "limit":
            expected.remove("/last")
            assert b"cannot discover records" in run.stderr and stats.read_text() == "prior", run.stderr
        else:
            assert json.loads(stats.read_bytes())["succeeded"] == len(expected)
        rows = [json.loads(line) for line in run.stdout.splitlines()]
        if flags[0] == "--discover":
            reports = [row["discovery"] for row in rows]
            assert not reports[2]["items"]
            assert any(r["items"] for r in reports) == (mode != "none")
            assert bool(reports[1]["issues"]) == (mode == "review")
        else:
            expected.remove("/empty")
            if flags[0] == "--collections":
                assert ("Sort by price" in rows[0]["collection"]["text"]) == ("--filter-controls" not in flags)
            else:
                assert "evening ferry" in rows[0]["article"]["text"]
        assert [row["source"] for row in rows] == [site.url + path for path in expected], rows
        result = run.stdout, run.stderr, stats.read_bytes(), run.returncode
        if not schedule:
            fixed = result
        else:
            assert result == fixed, (run.args, mode)


if __name__ == "__main__":
    binary, helper = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    with tempfile.TemporaryDirectory() as tmp:
        for pool in (None, helper):
            with origin(bool(pool), Pages) as site:
                stats = Path(tmp) / "stats"
                check(site, binary, pool, stats, ["--articles"])
                check(site, binary, pool, stats, ["--collections"])
                check(site, binary, pool, stats, ["--collections", "--filter-controls"])
                for mode in ("ok", "review", "none", "limit"):
                    check(site, binary, pool, stats, ["--discover"], mode)
    print("HTTP and HTTPS rolling reader rows, stats, and exit codes match fixed windows")
