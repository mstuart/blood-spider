"""Check listing-to-detail crawls on loopback. An optional second CLI writes legacy state."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

from journal import seal_manifest
from network import KeepAlive, server


SCHEMA = {"fields": [{"name": "title", "css": "h1"},
                     {"name": "price", "css": ".price", "type": "number"}]}
# Listings would pass the schema too. Details would discover extra pages if expanded.
LISTING = '<h1>Index</h1><b class="price">99</b>'
TRAPS = '<a rel="next" href="/trap">Next</a><a class="book" href="/extra">Another</a>'
PAGES = {
    "/one": LISTING + """<base href="/title/"><link rel="next" href="/two">
      <a class=book href=" a?ref=card#top ">A</a><a class=book href="a?ref=other">Again</a>
      <a class=book href="b">B</a><a class=book href="/two">Index 2</a>
      <a class=book href="/blocked">Blocked</a><a class=book href="/private">Denied</a>
      <a class=book rel=nofollow href="/skip">Skip</a><a class=book hidden href="/hidden">Hidden</a>
      <a class=book href="//127.0.0.1:1/foreign">External</a><a href="/other">Unrelated</a>""",
    "/two": LISTING + """<a href="/one">Next</a><a class=book href="/title/b#old">B</a>
      <a class=book href="/title/c">C</a>""",
    "/title/a": '<h1>Atlas</h1><b class="price">12.50</b>' + TRAPS,
    "/title/b": '<h1>Botany</h1><b class="price">7</b>' + TRAPS,
    "/title/c": '<h1>Clouds</h1><b class="price">10</b>' + TRAPS,
    "/ambiguous": LISTING + """<a class=book rel=next href="/left">Go</a>
      <a class=book rel=next href="/right">Go</a><a class=book href="/weaker">Next</a>
      <a class=book rel=prev href="/prev">Back</a><a class=book href="/title/c">C</a>""",
    "/none": '<meta name="robots" content="nofollow">' + LISTING + TRAPS,
    "/check": '<a class=book href="/bad">Bad price</a>',
    "/bad": '<h1>Damaged</h1><b class="price">unknown</b>',
    "/partial": '<a class=book href="/fail">Fail</a><a class=book href="/title/c">C</a>',
    "/collision": '<a rel=next href="/alias">Next</a><a class=book href="/title/a">A</a>',
}
ALL = ["/robots.txt", "/one", "/two", "/title/a", "/title/b", "/title/c"]


class Pages(KeepAlive):
    def do_GET(self):
        site = self.server
        with site.lock:
            site.visits[self.path] += 1
        if self.path == "/title/b" and site.pause:
            site.started.set()
            site.release.wait(10)
            self.close_connection = True
            return
        if self.path == "/fail":
            self.send_error(503)
            return
        if self.path == "/alias":
            self.send_response(302)
            self.send_header("Location", "/title/a")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        data = (site.robots if self.path == "/robots.txt" else PAGES.get(self.path, "")).encode()
        self.send_response(200 if data else 404)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def check(binary, old, folder, site):
    schema = folder / "detail.json"
    schema.write_text(json.dumps(SCHEMA))
    stats = folder / "stats.json"
    site.pause = False
    flags = ["--paginate", "--detail", "a.book", "--schema", schema]
    filters = ["--drop-query", "ref", "--deny-path", "/private"]

    def crawl(path, *extra):
        return ["crawl", site.url + path, "--delay-ms", "0", "--retries", "0", *extra]

    def run(args, requests=(), status=0, exe=binary):
        site.visits.clear()
        proc = subprocess.run([exe, *args], capture_output=True, text=True, timeout=15)
        assert proc.returncode == status, (args, proc, site.visits)
        assert site.visits == Counter(requests), (args, site.visits, requests)
        if status == 2:
            assert not proc.stdout, proc
            return
        if "--stream" in args or args[0] == "export":
            return [json.loads(line) for line in proc.stdout.splitlines()]
        return json.loads(proc.stdout)

    # Keep ordinary pagination readable across releases. Run even without an old executable.
    for mode in ("--state", "--journal"):
        target = folder / ("ordinary" + mode)
        path = target if mode == "--state" else target / "manifest.json"
        args = crawl("/one", "--stream", "--paginate", mode, target)
        seed = run([*args, "--limit", "1"], ALL[:2], exe=old)
        saved = path.read_bytes()
        for key in (b'"role":', b'"next_listing":', b'"detail":'):
            assert key not in saved
        assert run([*args, "--resume", "--limit", "1"]) == seed
        run([*args, "--resume", "--detail", "a.book", "--schema", schema], status=2)
        assert path.read_bytes() == saved
        ordinary = run([*args, "--resume"], ["/robots.txt", "/two"])
        assert [p["url"] for p in ordinary] == [site.url + "/one", site.url + "/two"]
        if mode == "--journal":
            assert run(["export", target]) == ordinary

    for args in (flags[1:], flags[:3], [*flags, "--follow", "a"], [*flags, "--follow-attr", "href"],
                 [*flags, "--articles"], [*flags, "--css", "h1"], [*flags, "--detail", "b"],
                 ["--paginate", "--detail", "[", "--schema", schema],
                 [*flags, "--stream", "--rolling", "--window", "2"]):
        run(crawl("/one", *args), status=2)

    live = crawl("/one", *flags, *filters, "--stats", stats)
    rows = run(live, ALL)
    assert [(r["source"], r["data"], r["ok"]) for r in rows] == [
        (site.url + "/title/a", {"title": "Atlas", "price": 12.5}, True),
        (site.url + "/title/b", {"title": "Botany", "price": 7}, True),
        (site.url + "/title/c", {"title": "Clouds", "price": 10}, True)]
    assert json.loads(stats.read_text()) == dict(attempted=5, succeeded=5, skipped=0, pending=0, failed=0, failures=[])
    assert run([*live, "--stream", "--jobs", "4"], ALL) == rows
    assert run([*live, "--depth", "1"], ALL[:-1]) == rows[:2]
    assert run(crawl("/ambiguous", *flags), ["/robots.txt", "/ambiguous", "/title/c"]) == rows[-1:]
    for jobs in ("1", "2"):
        assert run(crawl("/collision", *flags, "--jobs", jobs),
                   ["/robots.txt", "/collision", "/alias", "/title/a"]) == rows[:1]
    assert run(crawl("/none", *flags), ["/robots.txt", "/none"], 1) == []
    bad = run(crawl("/check", *flags), ["/robots.txt", "/check", "/bad"], 1)
    assert len(bad) == 1 and not bad[0]["ok"] and bad[0]["data"]["price"] is None
    assert bad[0]["checks"][1]["status"] == "invalid"
    assert run(crawl("/partial", *flags, "--keep-going", "--stats", stats),
               ["/robots.txt", "/partial", "/fail", "/title/c"], 1) == rows[-1:]
    assert json.loads(stats.read_text())["failures"] == [dict(index=1, depth=1, kind="http", status=503)]

    state = folder / "state"
    args = [*live, "--state", state]
    assert run([*args, "--limit", "3"], ALL[:4]) == rows[:1]
    assert json.loads(stats.read_text())["pending"] == 2
    saved = state.read_bytes()
    assert saved == seal_manifest(saved)
    changed = saved.replace(b'"role":"detail"', b'"role":"listing"', 1)
    assert changed != saved
    state.write_bytes(seal_manifest(changed))
    run([*args, "--resume"], status=2)
    state.write_bytes(saved)
    assert run([*args, "--resume", "--stream"], ["/robots.txt", "/title/b", "/title/c"]) == rows
    assert run([*args, "--resume"]) == rows

    # Refresh robots for the original URL too, even after query removal.
    assert run([*args, "--limit", "1"], ALL[:2], 1) == []
    previous = site.robots
    site.robots += "Disallow: /title/a?ref=card\n"
    assert run([*args, "--resume"], ["/robots.txt", "/two", "/title/b", "/title/c"]) == rows[1:]
    site.robots = previous

    # Interrupt a real child request with one committed detail and two pending.
    directory = folder / "journal"
    manifest = directory / "manifest.json"
    args = [*live, "--jobs", "1", "--stream", "--journal", directory]
    site.pause = True
    site.started = threading.Event()
    site.release = threading.Event()
    site.visits.clear()
    with subprocess.Popen([binary, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as child:
        try:
            assert site.started.wait(10)
        finally:
            child.kill()
            site.pause = False
            site.release.set()
        out, err = child.communicate(timeout=10)
        assert [json.loads(line) for line in out.splitlines()] == rows[:1], err
    assert site.visits == Counter(ALL[:-1])
    saved = manifest.read_bytes()
    assert json.loads(saved)["cursor"] == 3
    export = ["export", directory, "--schema", schema]
    resume = [*args, "--resume"]
    assert run(export) == rows[:1]
    run(["a.other" if x == "a.book" else x for x in resume], status=2)
    assert manifest.read_bytes() == saved
    for old_value, new_value in ((b'"role":"listing"', b'"role":"detail"'),
                                 (b'"role":"detail"', b'"role":"other"'),
                                 (b'"next_listing":1', b'"next_listing":2'),
                                 (b'"paginate":true', b'"paginate":false'),
                                 (b'"detail":"a.book"', b'"detail":"["')):
        altered = saved.replace(old_value, new_value)
        assert altered != saved
        manifest.write_bytes(seal_manifest(altered))
        run(export, status=2)
        run(resume, status=2)
    # Recompute both digests. Even a hidden listing's segment must match its role.
    listing = directory / "page-0.json"
    original = listing.read_bytes()
    changed = original.replace(b'"role":"listing"', b'"role":"detail"')
    assert changed != original
    listing.write_bytes(changed)
    manifest.write_bytes(seal_manifest(saved.replace(hashlib.sha256(original).hexdigest().encode(),
                                                    hashlib.sha256(changed).hexdigest().encode())))
    run(export, status=2)
    run(resume, status=2)
    listing.write_bytes(original)
    manifest.write_bytes(saved)
    assert run(resume, ["/robots.txt", "/title/b", "/title/c"]) == rows
    assert run(resume) == rows == run(export)
    assert [p["depth"] for p in run(["export", directory])] == [1, 1, 2]
    report = run(["audit", directory, "--schema", schema, "--min-coverage", "100"])
    assert report["pages"] == report["covered"] == report["verified"] == 3


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, server(Pages) as fixture:
        check(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else sys.argv[1], Path(tmp), fixture)
    print("Verified detail request counts, checked rows, pagination, checkpoints and offline replay")
