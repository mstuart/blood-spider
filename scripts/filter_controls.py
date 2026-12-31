"""Check opt-in collection filtering on files, JSONL, crawls and journal replay."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread

CLI = Path(sys.argv[1]).resolve(strict=True)
FLAG = "--filter-controls"
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/collection.html"
INDEX = EXAMPLE.read_text(encoding="utf-8").replace(
    "<main>", '<main><div class="filter-options">Sizes</div>'
)
FERRIES = "Ferries\n\nWest Pier 08:30\n\nNorth Pier 09:15"
REPEATED = (
    '<main><div class="filter-options">Sizes</div>'
    '<ul><li>North</li><li>North</li></ul><a class="btn">Buy</a></main>'
)
PAGES = {
    "/robots.txt": "User-agent: *\nAllow: /\n",
    "/": INDEX,
    "/west": '<main><a class="button">Open</a></main><p>Other</p>',
    # Removing a control from the result should not change link discovery.
    "/north": '<main><a class="btn" href="/east">Go</a><p>North Pier</p></main>',
    "/east": REPEATED,
}


def run(*args, status=0, data=b""):
    result = subprocess.run([CLI, *args], input=data, capture_output=True, timeout=30)
    assert result.returncode == status, (args, result.returncode, result.stderr)
    if status == 2:
        assert not result.stdout, (args, result.stdout[:100])
    return result.stdout.decode("utf-8")


def value(text, region="main"):
    return {"text": text, "blocks": len(text.split("\n\n")) if text else 0, "region": region}


def files_and_batch(folder):
    file = folder / "saved page.html"
    file.write_text(INDEX, encoding="utf-8")
    assert json.loads(run("collection", file)) == value("Sizes\n\n" + FERRIES)
    assert json.loads(run("collection", file, FLAG)) == value(FERRIES)
    assert run("collection", file, "--text", FLAG) == FERRIES + "\n"
    for cmd in ("article", "markdown", "discover"):
        run(cmd, file, FLAG, status=2)
    run("collection", file, FLAG, FLAG, status=2)

    # Exactly 40% of nonspace characters survive in the first page. Keep
    # the original below that threshold, on empty output or a region change.
    cases = [
        ("<main><div class='filters'>北南西</div><p>A B</p></main>", value("A B")),
        ("<main><div class='filters'>Four</div><p>北 南</p></main>", value("Four\n\n北 南")),
        ("<main><a class='button'>Open</a></main>", value("Open")),
        (PAGES["/west"], value("Open")),
        ("<main>Alpha</main><div class='filters'><main>Beta</main></div>",
         value("Alpha\n\nBeta", "document")),
        ("<p>North Pier</p><div class='toolbar'>Edit</div>", value("North Pier", "document")),
        ("<nav>Only</nav>", value("", "document")),
        (REPEATED, value("North\n\nNorth")),
    ]
    for html, expected in cases:
        file.write_text(html, encoding="utf-8")
        status = 0 if expected["blocks"] else 1
        assert json.loads(run("collection", file, FLAG, status=status)) == expected, html

    single = (json.dumps(INDEX) + "\n").encode()
    assert json.loads(run("batch", "collection", FLAG, data=single)) == {
        "ok": True, "collection": value(FERRIES)
    }
    data = "".join(json.dumps(html, ensure_ascii=False) + "\r\n" for html, _ in cases).encode()
    raw = run("batch", "collection", FLAG, data=data, status=1)
    assert [json.loads(row) for row in raw.splitlines()] == [
        {"ok": bool(expected["blocks"]), "collection": expected} for _, expected in cases
    ]
    for args in (("article", FLAG), ("markdown", FLAG), ("collection", FLAG, FLAG),
                 ("collection", FLAG, "--large-file")):
        run("batch", *args, status=2)

    file.write_text("<script>" + "x" * 2097152 + "</script>" + INDEX, encoding="utf-8")
    run("collection", file, FLAG, status=2)
    assert run("collection", file, FLAG, "--large-file", "--text") == FERRIES + "\n"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.requests.append(self.path)
        raw = PAGES.get(self.path, "").encode()
        self.send_response(200 if raw else 404)
        self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def crawl_and_replay(folder):
    journal = folder / "saved site"
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as site:
        site.requests = []
        root = f"http://127.0.0.1:{site.server_port}"
        thread = Thread(target=site.serve_forever, daemon=True)
        thread.start()
        try:
            run("collection", root, FLAG, "--large-file", status=2)
            for flags in ([], ["--articles"], ["--discover"], ["--css", "a"], ["--collections", FLAG]):
                run("crawl", root, *flags, FLAG, status=2)
            assert not site.requests, site.requests
            assert json.loads(run("collection", root, FLAG)) == value(FERRIES)
            expected = [
                {"source": root + path, "collection": value(text)}
                for path, text in (("/", FERRIES), ("/west", "Open"), ("/north", "North Pier"),
                                   ("/east", "North\n\nNorth"))
            ]
            args = ["crawl", root, "--delay-ms", "0", "--depth", "2"]
            assert json.loads(run(*args, FLAG, "--collections")) == expected
            raw = run(*args, "--collections", FLAG, "--stream", "--journal", journal)
            assert [json.loads(row) for row in raw.splitlines()] == expected
        finally:
            site.shutdown()
            thread.join()

    assert run("export", journal, "--collections", FLAG) == raw
    plain = run("export", journal, "--collections")
    assert json.loads(plain.splitlines()[0])["collection"] == value("Sizes\n\n" + FERRIES)
    for flags in ([], ["--articles"], ["--discover"], ["--css", "a"], ["--collections", FLAG]):
        run("export", journal, *flags, FLAG, status=2)


with tempfile.TemporaryDirectory() as directory:
    files_and_batch(Path(directory))
    crawl_and_replay(Path(directory))
print("Collection control filtering, fallbacks, batch, crawl and journal replay passed")
