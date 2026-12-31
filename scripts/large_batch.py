"""Check opt-in reader size, file equivalence, stream isolation and framing."""

import json
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ
import subprocess
import sys
import tempfile

EXE = Path(sys.argv[1]).resolve(strict=True)
LARGE = "--large-file"
PAGE_LIMIT = 2 << 20
WIRE_LIMIT = 4 << 20
SAMPLE = (
    '<nav>Index</nav><main><div class="filters">Sizes</div>'
    '<article><h1>Sunday service</h1><p>Every Sunday the ferry leaves '
    'the <strong>north pier</strong> for Café Island at noon.</p></article></main>'
)


def frame(html):
    return json.dumps(html, ensure_ascii=False).encode() + b"\n"


def padded(size, html=SAMPLE):
    extra = size - len(html.encode()) - len("<script></script>")
    assert extra >= 0
    return "<script>" + "x" * extra + "</script>" + html


def batch(*args, data=b"", status=0):
    proc = subprocess.run([EXE, "batch", *args], input=data, capture_output=True, timeout=30)
    assert proc.returncode == status, (args, proc.returncode, proc.stderr[:300])
    assert not proc.stdout or proc.stdout.endswith(b"\n")
    return [json.loads(line) for line in proc.stdout.splitlines()]


def reference(path, mode, *flags):
    proc = subprocess.run([EXE, mode, path, LARGE, *flags], capture_output=True, timeout=30)
    assert proc.returncode == 0, (mode, flags, proc.stderr[:300])
    if mode in ("article", "collection"):
        return {"ok": True, mode: json.loads(proc.stdout)}
    text = proc.stdout.decode()
    if mode == "prose" and not flags:
        return {"ok": True, "text": text.removesuffix("\n")}
    return {"ok": True, "markdown": text}


def error(reason):
    return {"ok": False, "error": reason}


# Quotes and UTF-8 bytes distinguish decoded HTML size from JSON line size.
small = frame(SAMPLE)
at_cap = frame(padded(PAGE_LIMIT))
above = frame(padded(PAGE_LIMIT + 1))
large = padded(2_916_924)
with tempfile.TemporaryDirectory() as root:
    page = Path(root) / "large.html"
    page.write_bytes(large.encode())
    for mode, *flags in [
        ("article",), ("markdown",), ("markdown", "--main"),
        ("prose",), ("prose", "--markdown"),
        ("collection",), ("collection", "--filter-controls"),
    ]:
        expected = reference(page, mode, *flags)
        assert batch(mode, *flags, data=at_cap + above + small, status=1) == [
            expected, error("limit"), expected
        ]
        assert batch(mode, LARGE, *flags, data=frame(large)) == [expected]
        mixed = above + b'{}\n"\\uD800"\n"\xff"\n' + small
        assert batch(mode, *flags, LARGE, data=mixed, status=1) == [
            expected, error("expected_string"), error("invalid_json"), error("invalid_utf8"), expected
        ]
        assert batch(mode, *flags, LARGE, LARGE, status=2) == []
        if flags:
            assert batch(mode, LARGE, *flags, *flags, status=2) == []

for args in [
    ("article", "--text"), ("collection", "--main"), ("prose", "--main"),
    ("markdown", "--markdown"), ("markdown", "--repair-html"), ("markdown", "file.html"),
    ("css",), ("xpath",), ("css", "a"), ("xpath", "//a"), ("links",),
    ("jsonld",), ("extract",), ("unknown",),
]:
    assert batch(*args, LARGE, data=small, status=2) == []

# No input string names a file or a URL, even when the flag is present.
for literal in ("examples/prose.html", "https://example.invalid/"):
    assert batch("markdown", LARGE, data=frame(literal)) == [
        {"ok": True, "markdown": literal + "\n"}
    ]

# A broken legacy conditional can hide the body, requiring the original source.
legacy = (
    "<html><head><!--[if lt IE 10]><![else]--><script>x()</script><![endif]--></head><body>"
    "<!--[if lt IE 10]><p>Upgrade your browser.</p><![endif]-->"
    "<article><h1>Depot tour</h1><p>The old tram depot opens to the public on Saturday.</p></article>"
    "</body></html>"
)
story, = batch("article", LARGE, data=frame(padded(PAGE_LIMIT + 1, legacy)))
assert story["ok"] and story["article"]["text"] == "The old tram depot opens to the public on Saturday."

# The line limit includes JSON escaping and excludes LF or CRLF.
wire = frame(padded(WIRE_LIMIT - 2, "<p>Port</p>"))[:-1]
assert len(wire) == WIRE_LIMIT
port = {"ok": True, "markdown": "Port\n"}
assert batch("markdown", LARGE, data=wire + b"\r\n" + wire + b"\n") == [port, port]
escaped = wire.replace(b"xx", b'\\"x', 1)
assert len(escaped) == WIRE_LIMIT + 1
for bad in (escaped + b"\n", wire + b" \r\n", wire):
    assert batch("markdown", LARGE, data=frame("Port") + bad, status=2) == [port]

# Keep tree and traversal limits, and continue after each bad page.
limits = b"".join(frame(padded(PAGE_LIMIT + 1, bad)) for bad in ("<br>" * 100001, "<div>" * 140))
assert batch("markdown", LARGE, data=limits + frame("Port"), status=1) == [
    error("limit"), error("limit"), port
]

# A caller can wait for each reply before sending the next frame, even after an error.
with subprocess.Popen([EXE, "batch", "markdown", "--main", LARGE], stdin=subprocess.PIPE,
                      stdout=subprocess.PIPE) as proc, DefaultSelector() as selector:
    try:
        selector.register(proc.stdout, EVENT_READ)
        for data, expected in [
            (frame(padded(PAGE_LIMIT + 1, "<main>Port</main>")), port),
            (b"null\n", error("expected_string")),
            (frame("<nav>Index</nav>"), {"ok": False, "markdown": ""}),
            (frame("<main>Return</main>"), {"ok": True, "markdown": "Return\n"}),
        ]:
            proc.stdin.write(data)
            proc.stdin.flush()
            assert selector.select(timeout=15), "batch reply stalled on open stdin"
            assert json.loads(proc.stdout.readline()) == expected
        proc.stdin.close()
        assert proc.wait(timeout=15) == 1 and proc.stdout.read() == b""
    finally:
        if proc.poll() is None:
            proc.kill()

print("Verified large batch readers, file equivalence, limits and isolated frames")
