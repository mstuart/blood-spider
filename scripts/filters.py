"""Exercise bounded per-crawl path and query rules on a loopback site."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from network import KeepAlive, server

RULES = ("--allow-path", "/docs/", "--allow-path", "/sale/",
         "--deny-path", "/docs/private", "--drop-query", "ref", "--drop-query", "utm_source")
ROBOTS = "User-agent: *\nDisallow: /docs/raw?ref=deny\nDisallow: /docs/clean$\n"
RETAINED = "/docs/a?x=a+b&x=a%20b&flag&&y=%2f%3D"
ROOT = """
<a href="/deny">out of scope</a>
<a href="/docs/private/area">denied</a>
<a href="/docs/%70rivate/area">encoded</a>
<a href="/docs/raw?ref=deny">disallowed before cleaning</a>
<a href="/docs/clean?ref=ok">disallowed after cleaning</a>
<a href="/docs/a?ref=1&amp;x=a+b&amp;x=a%20b&amp;flag&amp;&amp;y=%2f%3D">first</a>
<a href="/docs/a?x=a+b&amp;utm_source=2&amp;x=a%20b&amp;flag&amp;&amp;y=%2f%3D">duplicate</a>
<a href="/sale/b?utm_source=one&amp;ref&amp;ref=3">second</a>
<a href="/docs/blocked">blocked redirect</a>
<a href="/docs/ok">allowed redirect</a>
<a href="https://example.invalid/docs/">external</a>
<a href="/docs/ignored" rel="nofollow">nofollow</a>
"""


CUSTOM = """
<base href="/docs/">
<a class="item" href="wrong" data-url="one?ref=x">One</a>
<a class="item" data-url="one?ref=y">Duplicate</a>
<a class="item" data-url="/sale/two">Two</a>
<a class="item" href="fallback">Missing</a>
<a class="item" data-url="three" rel="nofollow">Ignore</a>
<a class="item" data-url="//example.invalid/other">Off site</a>
<a class="item" data-url="raw?ref=deny">Excluded before cleanup</a>
<a class="item" data-url="clean?ref=ok">Excluded after cleanup</a>
<a class="item" data-url="private/4">Filtered</a>
<a data-url="ignored">Other</a>
"""


class Site(KeepAlive):
    def do_GET(self):
        site = self.server
        with site.lock:
            site.visits[self.path] += 1
        redirect = {"/docs/blocked": "/docs/private/hop", "/docs/ok": "/sale/c?ref=1"}.get(self.path)
        body = {"/robots.txt": site.robots, "/": ROOT, "/custom": CUSTOM,
                "/start": '<a href="/docs/next?ref=x" rel="next">go</a>'}.get(self.path, "<p>ok</p>")
        data = body.encode()
        self.send_response(302 if redirect else 200)
        if redirect:
            self.send_header("Location", redirect)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def crawl(site, path, *args, status=0):
    site.visits.clear()
    result = subprocess.run([EXE, "crawl", site.url + path, "--depth", "1",
                             "--jobs", "2", "--retries", "0", "--delay-ms", "0", *args],
                            timeout=15, env=ENV, capture_output=True, text=True)
    assert result.returncode == status, (args, result, site.visits)
    if status:
        assert not site.visits and not result.stdout, (site.visits, result.stdout)
        return
    rows = ([json.loads(line) for line in result.stdout.splitlines()]
            if "--stream" in args else json.loads(result.stdout))
    return [row["url"].removeprefix(site.url) for row in rows]


def check(site, folder):
    site.robots = ROBOTS
    assert crawl(site, "/", *RULES) == ["/", RETAINED, "/sale/b", "/sale/c"]
    assert site.visits == dict.fromkeys(["/robots.txt", "/", RETAINED, "/sale/b",
                                        "/docs/blocked", "/docs/ok", "/sale/c"], 1), site.visits
    assert crawl(site, "/", *RULES, "--limit", "2") == ["/", RETAINED]
    assert site.visits == {"/robots.txt": 1, "/": 1, RETAINED: 1}
    selector = ("--follow", ".item", "--follow-attr", "DATA-URL")
    flags = (*selector, *RULES)
    assert crawl(site, "/custom", *flags) == ["/custom", "/docs/one", "/sale/two"]
    assert site.visits == dict.fromkeys(["/robots.txt", "/custom", "/docs/one", "/sale/two"], 1)
    for storage in [("--state", folder / "custom.json"), ("--stream", "--journal", folder / "custom")]:
        assert crawl(site, "/custom", *flags, *storage, "--limit", "1") == ["/custom"]
        crawl(site, "/custom", *RULES, "--follow", ".item", *storage, "--resume", status=2)
        crawl(site, "/custom", *RULES, "--follow", ".item", "--follow-attr", "href",
              *storage, "--resume", status=2)
        assert crawl(site, "/custom", *flags, *storage, "--resume") == ["/custom", "/docs/one", "/sale/two"]
    for args in [("--follow-attr", "href"), ("--follow", "a", "--follow-attr", "a href"),
                 ("--follow", ".item", "--follow-attr", "x" * 129), ("--paginate", *selector),
                 ("--allow-path", "relative"), ("--deny-path", "/x?key"),
                 ("--drop-query", "bad&key"), ("--drop-query", "x" * 65),
                 ("--allow-path", "/" + "x" * 256), ("--allow-path", "/", "--allow-path", "/"),
                 tuple(arg for i in range(17) for arg in ("--deny-path", f"/{i}"))]:
        crawl(site, "/", *args, status=2)
    for storage in [("--state", folder / "queue.json"), ("--stream", "--journal", folder / "journal")]:
        site.robots = ROBOTS
        flags = (*storage, "--paginate")
        assert crawl(site, "/start", *flags, *RULES, "--limit", "1") == ["/start"]
        manifest = storage[-1] if "--state" in storage else storage[-1] / "manifest.json"
        saved = manifest.read_bytes()
        assert json.loads(saved)["queue"][1]["original"] == site.url + "/docs/next?ref=x"
        crawl(site, "/start", *flags, "--resume", status=2)
        crawl(site, "/start", *flags, *RULES, "--drop-query", "extra", "--resume", status=2)
        assert manifest.read_bytes() == saved
        manifest.write_bytes(saved.replace(b"/docs/next?ref=x", b"/docs/else?ref=x"))
        crawl(site, "/start", *flags, *RULES, "--resume", status=2)
        manifest.write_bytes(saved)
        # Both the original and the stripped URL must still pass robots on resume.
        site.robots += "Disallow: /docs/next?ref=x\n"
        assert crawl(site, "/start", *flags, *RULES, "--resume") == ["/start"]
        assert site.visits == {"/robots.txt": 1}
    site.robots = ROBOTS
    assert crawl(site, "/start", "--paginate", *RULES) == ["/start", "/docs/next"]
    assert crawl(site, "/start", "--paginate") == ["/start", "/docs/next?ref=x"]


if __name__ == "__main__":
    EXE = Path(sys.argv[1]).resolve(strict=True)
    ENV = dict(os.environ, NO_PROXY="*", no_proxy="*")
    with tempfile.TemporaryDirectory() as tmp, server(Site) as site:
        check(site, Path(tmp))
    print("Verified path filters, query retention, robots, redirects, budgets and resume")
