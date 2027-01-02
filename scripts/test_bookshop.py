"""Exercise the documented bookshop crawl across a directory change and replay."""

import csv
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from network import KeepAlive, server

HERE = Path(__file__).resolve().parents[1] / "examples/bookshop"
SCHEMA = HERE / "books.json"
PAGES = {
    "/robots.txt": b"User-agent: *\nAllow: /\n",
    "/": (HERE / "index.html").read_bytes(),
    "/catalogue/page-2.html": (HERE / "catalogue/page-2.html").read_bytes(),
}


class Bookshop(KeepAlive):
    def do_GET(self):
        with self.server.lock:
            self.server.visits[self.path] += 1
        if self.path not in PAGES:
            self.send_error(404)
            return
        data = PAGES[self.path]
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def check(binary, work):
    def run(*args, status=0):
        result = subprocess.run(
            [binary, *args], cwd=work, env={**os.environ, "PATH": str(work)},
            capture_output=True, encoding="utf-8", timeout=15, check=False,
        )
        assert result.returncode == status, (args, result.returncode, result.stderr)
        return result.stdout

    journal = work / "pages"
    with server(Bookshop) as host:
        url = host.url
        catalog = url + "/catalogue/"
        expected = [
            ("Field Notes from the Estuary", "£18.50", catalog + "estuary.html"),
            ("Reading Lights", "£9.75", catalog + "lights.html"),
            ("Tides, Second Edition", "£12.00", catalog + "tides.html?edition=2"),
        ]
        crawl = ("crawl", url + "/", "--follow", "li.next a", "--depth", "1", "--limit", "2",
                 "--schema", SCHEMA)
        text = run(*crawl, "--format", "csv")
        rows = list(csv.DictReader(io.StringIO(text)))
        assert [(r["title"], r["price"], r["link"]) for r in rows] == expected, rows
        assert all(r["_status"] == "ok" and r["_key"] == r["link"] for r in rows)
        assert host.visits == dict.fromkeys(PAGES, 1), host.visits
        host.visits.clear()
        stream = run(*crawl, "--stream", "--journal", journal)
        assert host.visits == dict.fromkeys(PAGES, 1), host.visits
        single = json.loads(run("extract", catalog + "page-2.html", "--schema", SCHEMA))
        assert single[0]["key"] == expected[-1][2]

    # Saved URLs remain available to the journal after the server stops.
    replay = run("export", journal, "--schema", SCHEMA)
    assert replay == stream
    assert [json.loads(line)["data"]["link"] for line in replay.splitlines()] == [row[2] for row in expected]
    audit = json.loads(run("audit", journal, "--schema", SCHEMA, "--min-coverage", "100"))
    assert audit["verified"] == 3 and audit["covered"] == 2

    # Files have no implicit HTTP origin. An explicit base makes them portable.
    page = HERE / "catalogue/page-2.html"
    run("extract", page, "--schema", SCHEMA, status=1)
    local = work / "saved.html"
    local.write_text(page.read_text(encoding="utf-8").replace(
        "<head>", '<head><base href="https://books.example/list/">'), encoding="utf-8")
    run("extract", local, "--schema", SCHEMA, status=1)  # The two selectors resolve to different keys.
    local.write_text(local.read_text(encoding="utf-8").replace("/list/", "/catalogue/"), encoding="utf-8")
    row, = json.loads(run("extract", local, "--schema", SCHEMA))
    assert row["key"] == "https://books.example/catalogue/tides.html?edition=2"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        check(Path(sys.argv[1]).resolve(strict=True), Path(directory))
    print("Bookshop links, CSV, journal replay, coverage and saved pages passed")
