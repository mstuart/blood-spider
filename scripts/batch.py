"""Check the offline batch protocol and single-page equivalence."""
import json
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ
import subprocess
import sys
import tempfile

BINARY = Path(sys.argv[1]).resolve()


def run(mode, data, status=0):
    result = subprocess.run([BINARY, "batch", mode], input=data, capture_output=True, timeout=15)
    assert result.returncode == status, (mode, result.returncode, result.stderr)
    assert not result.stdout or result.stdout.endswith(b"\n")
    return [json.loads(line) for line in result.stdout.splitlines()]


def frame(html):
    return json.dumps(html, ensure_ascii=False).encode() + b"\n"


def reference(mode, html, path):
    path.write_text(html, encoding="utf-8")
    result = subprocess.run([BINARY, mode, path], capture_output=True, timeout=15)
    assert result.returncode in (0, 1), result.stderr
    value = json.loads(result.stdout) if mode == "article" else result.stdout.decode()
    return {"ok": result.returncode == 0, mode: value}


pages = [
    '<h1>Harbor</h1>\n<p>Boats leave at noon on Fridays and Saturdays.</p>',
    '<article><p>Η επόμενη αναχώρηση θα γίνει στις πέντε.</p></article>',
    '<p>' + 'South "Pier" \\ ' * 2000 + '</p>',
    '<table><tr><th>Stop</th></tr><tr><td>East | West</td></tr></table>',
    '<h1>Title only</h1>',
    '',
]
with tempfile.TemporaryDirectory() as tmp:
    for mode in ("article", "markdown"):
        path = Path(tmp) / "page.html"
        expected = [reference(mode, html, path) for html in pages]
        assert run(mode, b"") == []
        assert run(mode, frame(pages[0]) * 100) == expected[:1] * 100
        assert run(mode, b"".join(map(frame, pages)), 1) == expected
        if mode == "article":
            nested = "<div>" * 140 + pages[0] + "</div>" * 140
            assert run(mode, frame(nested)) == [reference(mode, nested, path)]
        depth = 1025 if mode == "article" else 140
        bad = [b'"\xff"\n', b'{}\n', b'\n', b'bad\n', b'"a" "b"\n', b'"\\uD800"\n',
               frame("<div>" * depth), frame("x" * (2097152 + 1))]
        reasons = ["invalid_utf8", "expected_string", "invalid_json", "invalid_json",
                   "invalid_json", "invalid_json", "limit", "limit"]
        records = run(mode, b"".join(bad) + frame(pages[1]).replace(b"\n", b"\r\n"), 1)
        assert records[:-1] == [{"ok": False, "error": name} for name in reasons], records[:-1]
        assert records[-1] == expected[1]
        assert run(mode, frame(pages[0]) + b'"partial"', 2) == expected[:1]

# Neither a URL nor a local name is interpreted as a source.
for literal in ("examples/article.html", "https://example.invalid/"):
    assert run("markdown", frame(literal)) == [{"ok": True, "markdown": literal + "\n"}]
# A blank frame, CR and LF across a read boundary, then a complete frame.
split = b'\n' + b' ' * (16384 - 5) + b'"a"\r\n' + frame("b")
assert run("markdown", split, 1) == [
    {"ok": False, "error": "invalid_json"},
    {"ok": True, "markdown": "a\n"},
    {"ok": True, "markdown": "b\n"},
]
# Pad the JSON, keeping the rendered result small on both sides of 512 KiB.
cutoff = 512 * 1024
rows = [frame(value).rjust(size + 1, b' ') for value, size in
        (("a", cutoff - 1), ("β", cutoff), ("c", cutoff + 1))]
assert run("markdown", b"".join(rows) + frame("d")) == [
    {"ok": True, "markdown": value + "\n"} for value in ("a", "β", "c", "d")]
bad_utf8 = b'"\xff"\n'.rjust(cutoff + 1, b' ')
bad_json = b'"\\uD800"\n'.rjust(cutoff + 1, b' ')
assert run("markdown", bad_utf8 + rows[1] + bad_json + frame("d"), 1) == [
    {"ok": False, "error": "invalid_utf8"},
    {"ok": True, "markdown": "β\n"},
    {"ok": False, "error": "invalid_json"},
    {"ok": True, "markdown": "d\n"},
]
wire = b' ' * (4194304 - 3) + b'"x"'
for ending in (b"\n", b"\r\n"):
    assert run("markdown", wire[1:] + ending + wire + ending) == [
        {"ok": True, "markdown": "x\n"}] * 2
    assert run("markdown", wire + b" " + ending + frame("d"), 2) == []
assert run("unknown", b"", 2) == []

def links(base, data, status=0):
    proc = subprocess.run([BINARY, "batch", "links", base], input=data, capture_output=True, timeout=10)
    assert proc.returncode == status, (proc.returncode, proc.stderr)
    return [json.loads(line) for line in proc.stdout.splitlines()]


base = "https://sample.invalid/news/one"
valid = ("<base href='../'><a href='story'>Read</a><area href='story#more'>"
         "<a href='https://else.invalid/'>Away</a><a rel='nofollow' href='hidden'>")
assert links(base, frame(valid) + frame("<meta name=robots content=nofollow>" + valid)) == [
    {"ok": True, "links": ["https://sample.invalid/story"]}, {"ok": True, "links": []}]
for bad_url in ("file:///tmp/", "http://name:secret@sample.invalid/", "relative"):
    assert links(bad_url, frame(valid), 2) == []
large = "".join(f"<a href='/{n}'></a>" for n in range(1000))
assert links(base, frame(large) + frame(""), 1) == [
    {"ok": False, "error": "limit"}, {"ok": True, "links": []}]

for mode, selector in (("css", "a::attr(href)"), ("xpath", "//a/@href")):
    data = frame("<a href='a'>α</a><a href='a'>b</a><a>skip</a>") + frame("no match")
    data += frame("<a href='x'></a>" * 1001) + frame("<a href='b'>c</a>")
    result = subprocess.run([BINARY, "batch", mode, selector], input=data, capture_output=True, timeout=10)
    assert result.returncode == 1
    assert [json.loads(row) for row in result.stdout.splitlines()] == [
        {"ok": True, "values": ["a", "a"]}, {"ok": True, "values": []},
        {"ok": False, "error": "limit"}, {"ok": True, "values": ["b"]}]
    bad = subprocess.run([BINARY, "batch", mode, "["], input=data, capture_output=True, timeout=10)
    assert bad.returncode == 2 and not bad.stdout

# Each completed frame must be readable even when stdin remains open.

with subprocess.Popen([BINARY, "batch", "markdown"], stdin=subprocess.PIPE,
                      stdout=subprocess.PIPE, bufsize=0) as proc, DefaultSelector() as selector:
    try:
        selector.register(proc.stdout, EVENT_READ)
        proc.stdin.write(frame("abc") + b'"def')
        assert selector.select(timeout=5), "reply stalled on partial frame"
        assert json.loads(proc.stdout.readline()) == {"ok": True, "markdown": "abc\n"}
        proc.stdin.write(b'"\n')
        assert selector.select(timeout=5), "reply stalled on open stdin"
        assert json.loads(proc.stdout.readline()) == {"ok": True, "markdown": "def\n"}
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
# Never reuse a previous origin, including after a malformed object.
records = [
    '{"url":"https://one.invalid/p","html":"<a href=q>"}',
    '{"url":"https://one.invalid/","\\u0075rl":"https://other.invalid/","html":""}',
    '{"html":"<a href=x>"}',
    '{"url":"file:///etc/","html":""}',
    '{"url":"https://two.invalid/sub/","html":"<a href=q>"}',
]
archive = subprocess.run([BINARY, "batch", "links"], input=("\n".join(records) + "\n").encode(),
                         timeout=10, capture_output=True)
assert archive.returncode == 1
assert [json.loads(row) for row in archive.stdout.splitlines()] == [
    {"ok": True, "links": ["https://one.invalid/q"]},
    {"ok": False, "error": "expected_page"},
    {"ok": False, "error": "expected_page"},
    {"ok": False, "error": "invalid_url"},
    {"ok": True, "links": ["https://two.invalid/sub/q"]},
]
print("Batch checks passed for conversions, selectors, links, recovery and framing")
