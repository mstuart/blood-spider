"""Check learning, review, and recovery across fresh CLI processes."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

BINARY = Path(sys.argv[1]).resolve()
FIXTURES = Path(__file__).resolve().parents[1] / "examples/memory"
CHANGED = FIXTURES / "changed.html"


def run(*args, status=0):
    p = subprocess.run([BINARY, *args], capture_output=True, timeout=15)
    assert p.returncode == status, (args, p.returncode, p.stderr)
    if status == 2:
        assert not p.stdout and p.stderr, (args, p.stdout)
    return p.stdout.decode()


def check_pages(directory, first, second, memory):
    original = memory.read_bytes()
    # Neither single snapshot explains the whole document.
    for snapshot in (first, second):
        rows = json.loads(run("extract", CHANGED, "--baseline", snapshot, "--recover-at", "75", status=1))
        assert any(row["data"]["price"] is None for row in rows)
    strict = json.loads(run("extract", CHANGED, "--memory", memory, status=1))
    assert [row["data"] for row in strict] == [{"sku": "A", "price": None}, {"sku": "B", "price": 19}]
    check = strict[0]["checks"][1]
    assert (check["status"], check["value"], check["confidence"]) == ("candidate", "14", 88)
    assert "best snapshot 1" in check["detail"] and "[data-field=due]" in check["detail"]
    output = directory / "rows.jsonl"
    run("extract", CHANGED, "--memory", memory, "--recover-at", "88", "--format", "jsonl", "--output", output)
    rows = [json.loads(line) for line in output.read_text().splitlines()]
    assert [r["data"]["price"] for r in rows] == [14, 19]
    assert [r["checks"][1]["status"] for r in rows] == ["recovered", "ok"]
    assert all(r["ok"] for r in rows)
    assert "price=recovered" in run("extract", CHANGED, "--memory", memory, "--recover-at", "75", "--format", "csv")
    assert json.loads(run("extract", CHANGED, "--memory", memory, "--recover-at", "89", status=1)) == strict
    page = directory / "changed.html"
    for extra, status in [
        ('<em itemprop="price">14</em>', "conflict"),
        ('<i class="total">20</i>', "conflict"),
        ('<i data-field="due">bad</i>', "ambiguous"),
    ]:
        page.write_text(CHANGED.read_text().replace("</article>", extra + "</article>", 1))
        rows = json.loads(run("extract", page, "--memory", memory, "--recover-at", "75", status=1))
        assert rows[0]["checks"][1]["status"] == status and rows[0]["data"]["price"] is None
        assert rows[1]["ok"]
    page.write_text(CHANGED.read_text().replace('"A"', '"C"'))
    assert run("extract", page, "--memory", memory, "--recover-at", "75", status=1) == ""
    assert memory.read_bytes() == original


def check_markerless_labels(directory):
    page, schema, memory = (directory / name for name in ("price.html", "price.json", "labels.json"))
    first, bare, marked = (directory / f"price-{name}.json" for name in ("first", "bare", "marked"))
    for path, css, html in [
        (first, ".price", "Total <b class=price>29</b>"),
        (bare, ".price", "<b class=price>30</b>"),
        (marked, ".total", "<b class=total data-field=due>30</b>"),
    ]:
        schema.write_text(json.dumps({"fields": [{"name": "price", "css": css, "type": "number"}]}))
        page.write_text(html)
        run("record", page, "--schema", schema, "--output", path)
    for latest, current, accepted in [
        (bare, "<b class=price>4</b>", ("ok", 90)),
        (marked, "<b class=price data-field=due>4</b>", ("recovered", 88)),
        (marked, "<b class=new data-field=due>4</b>", ("recovered", 88)),
    ]:
        run("learn", first, latest, "--approve", "--output", memory)
        page.write_text("Tax " + current)
        for flags in [(), ("--recover-at", "75")]:
            row, = json.loads(run("extract", page, "--memory", memory, *flags, status=1))
            check, = row["checks"]
            assert not row["ok"] and row["data"] == {"price": None}
            assert (check["status"], check["confidence"], check["value"]) == ("drift", 0, "")
            assert "snapshot 1" in check["detail"] and "preceding label" in check["detail"]
        page.write_text("Total " + current)
        row, = json.loads(run("extract", page, "--memory", memory, "--recover-at", "75"))
        check, = row["checks"]
        assert row["data"] == {"price": 4} and (check["status"], check["confidence"]) == accepted


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append(self.path)
        body = b"User-agent: *\nAllow: /\n" if self.path == "/robots.txt" else CHANGED.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def check_files(directory, first, second, memory):
    saved = [file.read_bytes() for file in (first, second, memory)]
    bad = directory / "bad.json"
    for args in [
        ("learn", first, second), ("learn", first, "--approve"),
        ("learn", first, first, "--approve"), ("learn", first, second, "--approve", "--output", second),
        ("learn", first, second, "--approve", "--approve"),
        ("learn", first, "https://example.org/sample.json", "--approve"),
        ("learn", *([first] * 9), "--approve"),
        ("extract", CHANGED, "--memory", memory, "--output", memory),
        ("extract", CHANGED, "--memory", memory, "--baseline", first),
        ("extract", CHANGED, "--memory", memory, "--css", "b"),
        ("extract", CHANGED, "--memory", memory, "--recover-at", "74"),
        ("extract", CHANGED, "--memory", memory, "--recover-at", "101"),
        ("replay", first, "--memory", memory),
    ]:
        run(*args, status=2)
    bad.write_bytes(first.read_bytes())
    run("learn", first, bad, "--approve", status=2)
    bad.write_text(first.read_text().replace('"value":"12"', '"value":"11"'))
    run("learn", bad, second, "--approve", "--output", memory, status=2)
    assert [file.read_bytes() for file in (first, second, memory)] == saved
    text = memory.read_text()
    for broken in [
        text[:-10], text.replace('"version":1', '"version":100'),
        text.replace('"version":1', '"version":1,"v\\u0065rsion":1'),
        text.replace('"status":"ok"', '"status":"recovered"', 1),
        text.replace('"value":"12"', '"value":"11"'),
        text.replace('"tag":"b"', '"tag":"i"'),
        text.replace('"type":"number"', '"type":"integer"', 1),
        text.replace('"approved":', '"path":"other.json","approved":'),
        text.replace('"html":', '"path":"other.json","html":', 1),
        '{"version":1,"approved":[]}',
    ]:
        assert broken != text
        bad.write_text(broken)
        run("extract", CHANGED, "--memory", bad, status=2)
    with bad.open("wb") as handle:
        handle.write(saved[2])
        handle.truncate((16 << 20) + 1)
    run("extract", CHANGED, "--memory", bad, status=2)
    with ThreadingHTTPServer(("127.0.0.1", 0), Site) as site:
        site.calls = []
        url = f"http://127.0.0.1:{site.server_port}"
        thread = threading.Thread(target=site.serve_forever, daemon=True)
        thread.start()
        try:
            bad.write_text(text.replace('"approved":', f'"url":"{url}/other","approved":'))
            run("extract", url + "/current", "--memory", bad, status=2)
            assert not site.calls
            rows = json.loads(run("extract", url + "/current", "--memory", memory, "--recover-at", "75"))
            assert site.calls == ["/robots.txt", "/current"] and rows[0]["data"]["price"] == 14, site.calls
        finally:
            site.shutdown()
            thread.join()


with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    first, second, memory = (directory / name for name in ("first.json", "second.json", "memory.json"))
    for path in (first, second):
        run("record", FIXTURES / f"{path.stem}.html", "--schema", FIXTURES / path.name, "--output", path)
    run("learn", first, second, "--approve", "--output", memory)
    assert run("learn", first, second, "--approve") == memory.read_text()
    assert json.loads(memory.read_text()) == {
        "version": 1, "approved": [json.loads(path.read_text()) for path in (first, second)]
    }
    check_pages(directory, first, second, memory)
    check_markerless_labels(directory)
    check_files(directory, first, second, memory)

print("Memory checks passed for learning, strict extraction, recovery, conflicts, and corrupt files")
