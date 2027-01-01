"""Exercise the public article entry points with no external network dependencies."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

BINARY = Path(sys.argv[1]).resolve()
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/article.html"
GUIDE = EXAMPLE.parent / "articles/saved-guide.html"
TEXT = ("The ferry will leave West Pier at 21:30 on Fridays from July.\n\n"
        "Tickets for the new crossing go on sale on Monday.")
PAGES = {
    "/": '<a href="/a">A</a> <a href="/b">B</a> <a href="/menu">C</a>',
    "/a": EXAMPLE.read_text(),
    "/b": "<article><h1>Ειδήσεις</h1><p>Ενημέρωση για την απογευματινή αναχώρηση.</p></article>",
    "/menu": "<nav>Useful links</nav>",
    "/robots.txt": "User-agent: *\nAllow: /\n",
}


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append(self.path)
        data = PAGES.get(self.path, "").encode()
        self.send_response(200 if data else 404)
        self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def run(*args, status=0):
    p = subprocess.run([BINARY, *args], capture_output=True, timeout=15)
    assert p.returncode == status, (args, p.returncode, p.stderr)
    return p.stdout.decode()


story = json.loads(run("article", EXAMPLE))
assert story == dict(title="Harbor ferry adds an evening crossing", author="Ada Lane",
                     published="2026-06-18T09:00:00Z", canonical="https://example.org/harbor/ferry",
                     text=TEXT, blocks=2)
news = EXAMPLE.parent / "articles/library-news.html"
services = EXAMPLE.parent / "articles/library-services.html"
announcement = run("article", news, "--text")
assert len(announcement.strip().split("\n\n")) == 2
assert "free of charge" in announcement and "20 cents" not in announcement
assert "20 cents" in run("markdown", news)
directory = run("markdown", services, "--focus")
assert "[###" not in directory
assert "](/printing)\n\n[Buy a book bag " in directory
assert "](/bags)\n\n[Book a room " in directory
for detail, destination in (("20 cents", "/printing"), ("five dollars", "/bags"), ("two weeks", "/rooms")):
    assert directory.count(detail) == 1 and directory.count(f"]({destination})") == 1
    label = directory.split(f"]({destination})")[0].rsplit("[", 1)[-1]
    assert detail in label
schema = services.with_name("services.json")
rows = json.loads(run("extract", services, "--schema", schema))
assert [row["key"] for row in rows] == ["/printing", "/bags", "/rooms"]
assert all(row["ok"] for row in rows)
assert rows[0]["data"] == {
    "destination": "/printing", "service": "Print a document",
    "description": "Color printing costs 20 cents a page at the public computers.",
}
with tempfile.TemporaryDirectory() as folder:
    changed = Path(folder) / "services.html"
    original = services.read_text()
    changed.write_text(original.replace("/bags", "/printing"))
    assert not run("extract", changed, "--schema", schema, status=1).strip()
    changed.write_text(original.replace("</p></div>", "</p><p>Other price</p></div>", 1))
    first = json.loads(run("extract", changed, "--schema", schema, status=1))[0]
    assert not first["ok"] and first["data"]["description"] is None
    assert any(check["name"] == "description" and check["status"] == "ambiguous"
               for check in first["checks"])
equipment = services.with_name("library-equipment.html")
width = '//main/dl/dt[normalize-space(.)="Width"]/following-sibling::*[1][self::dd]'
answer = ["90 cm between the outside edges of the frame"]
assert json.loads(run("xpath", equipment, "--xpath", width)) == answer
assert "Width\n\n" + answer[0] in run("markdown", equipment, "--focus")
with tempfile.TemporaryDirectory() as folder:
    changed = Path(folder) / "dimensions.html"
    original = equipment.read_text()
    changed.write_text(original.replace(">Height<", ">Width when folded<"))
    assert json.loads(run("xpath", changed, "--xpath", width)) == answer
    changed.write_text(original.replace("</dt><dd>90", "</dt><dt>Depth</dt><dd>90"))
    assert json.loads(run("xpath", changed, "--xpath", width, status=1)) == []
    changed.write_text(original.replace(">Height<", ">Width<"))
    assert len(json.loads(run("xpath", changed, "--xpath", width))) == 2
assert run("article", GUIDE, "--text", status=1) == ""
guide = json.loads(run("article", GUIDE, "--resolve-streams"))
assert guide["title"] == "How to photograph a changing shoreline"
assert guide["blocks"] == 4 and "Editor reminder" not in guide["text"]
assert guide["text"].startswith("Choose a spot") and guide["text"].endswith("the sand has shifted.")
with tempfile.TemporaryDirectory() as tmp:
    saved = GUIDE.read_text()
    variant = Path(tmp) / "guide.html"
    for changed in (
        saved.replace("<h1>How to photograph", "<h1>How to sketch"),
        saved.replace('<main class="reader">', '<main class="reader"><button>Open</button>', 1),
    ):
        assert changed != saved
        variant.write_text(changed)
        assert run("article", variant, "--resolve-streams", "--text", status=1) == ""

    file = Path(tmp) / "out.txt"
    assert run("article", EXAMPLE, "--text", "--output", file) == ""
    assert file.read_text() == TEXT + "\n"
    file.write_text("""<title>Weekly</title>
        <script type="application/ld+json">{"@graph":[
          {"@type":"Organization","name":"Weekly"},
          {"@type":"BlogPosting","headline":"Evening crossings","author":{"name":"Ada Lane"},
           "datePublished":"2024-05-10","url":"https://example.org/crossings"}
        ]}</script><article><p>The boats run until midnight on Fridays.</p></article>""")
    assert json.loads(run("article", file)) == dict(
        title="Evening crossings", author="Ada Lane", published="2024-05-10",
        canonical="https://example.org/crossings", text="The boats run until midnight on Fridays.", blocks=1)
    assert run("article", file, "--text") == "The boats run until midnight on Fridays.\n"
    file.write_text("""<html><head><title>Journal archive</title>
        <meta name="citation_title" content="Estuary tides">
        <meta name="citation_author" content="Jo Li">
        <meta name="citation_author" content="Sam Bell">
        <meta name="citation_date" content="2023/08/10"></head>
        <body><article><p>Researchers recorded the tides every day.</p></article></body></html>""")
    assert json.loads(run("article", file)) == dict(
        title="Estuary tides", author="Jo Li; Sam Bell", published="2023/08/10",
        canonical="", text="Researchers recorded the tides every day.", blocks=1)
    file.write_text("""<script type="application/ld+json">{"@type":"NewsArticle","author":[
          {"name":"Sam Bell"},{"@type":"Person","givenName":"Jo","familyName":"Li"}
        ]}</script><article><p>Researchers recorded the tides every day.</p></article>""")
    assert json.loads(run("article", file))["author"] == "Sam Bell; Jo Li"
    file.write_text("""<html><head><title>Research archive</title>
        <meta name="DC.title" content="Tide tables"><meta name="DCTERMS.creator" content="Ali Hart">
        <meta name="DC.Date.Issued" content="2008"><meta name="DCTERMS.modified" content="2019">
        </head><body><article><p>The tides were recorded at the main pier.</p></article></body></html>""")
    assert json.loads(run("article", file)) == dict(
        title="Tide tables", author="Ali Hart", published="2008",
        canonical="", text="The tides were recorded at the main pier.", blocks=1)
    file.write_text("""<html><head><title>Morning Bulletin</title>
        <meta name="parsely-title" content="New pier"><meta name="parsely-author" content="Nic Hall">
        <meta name="parsely-link" content="https://example.org/pier">
        <meta name="parsely-pub-date" content="2023-08-12T07:00:00Z"><meta name="parsely-type" content="post">
        </head><body><article><p>Work on the pier will start in September.</p></article></body></html>""")
    assert json.loads(run("article", file)) == dict(
        title="New pier", author="Nic Hall", published="2023-08-12T07:00:00Z",
        canonical="https://example.org/pier", text="Work on the pier will start in September.", blocks=1)
    file.write_text("<nav>Menu</nav>")
    assert run("article", file, "--text", status=1) == ""
    run("article", file, "--output", file, status=2)
    assert file.read_text() == "<nav>Menu</nav>"
    file.write_bytes(b"\xff")
    run("article", file, status=2)

with ThreadingHTTPServer(("127.0.0.1", 0), Site) as site:
    site.calls = []
    root = f"http://127.0.0.1:{site.server_port}"
    thread = threading.Thread(target=site.serve_forever, daemon=True)
    thread.start()
    try:
        assert json.loads(run("article", root + "/a")) == story
        assert json.loads(run("article", root + "/menu", status=1))["blocks"] == 0
        run("crawl", root + "/", "--articles", "--schema", "bad", status=2)
        for flags in ((), ("--format", "jsonl"), ("--stream",)):
            site.calls.clear()
            out = run("crawl", root + "/", "--articles", "--delay-ms", "0", "--depth", "1", *flags)
            rows = [json.loads(line) for line in out.splitlines()] if flags else json.loads(out)
            assert [row["source"] for row in rows] == [root + "/a", root + "/b"]
            assert rows[0]["article"] == story and rows[1]["article"]["title"] == "Ειδήσεις"
            assert sorted(site.calls) == sorted(PAGES), site.calls
    finally:
        site.shutdown()
        thread.join()
print("Article checks passed for saved HTML, live HTML, buffered exports and streams")
