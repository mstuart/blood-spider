#!/usr/bin/env python3
"""One request at a time over stdio. Run python3 scripts/interactive.py ./spider."""
import json
import os
import select
import subprocess
import sys
import time


def request(proc, ident, method, **params):
    req = dict(jsonrpc="2.0", method=method, params=params)
    if ident is not None:
        req["id"] = ident
    payload = (json.dumps(req, ensure_ascii=False) + "\n").encode()
    start = time.monotonic()
    proc.stdin.write(payload)
    proc.stdin.flush()
    if ident is None:
        return
    buffer = bytearray()
    while b"\n" not in buffer:
        remaining = start + 3 - time.monotonic()
        if remaining <= 0 or not select.select([proc.stdout], [], [], remaining)[0]:
            raise TimeoutError((method, ident, len(buffer)))
        chunk = os.read(proc.stdout.fileno(), 65536)
        if not chunk:
            raise EOFError(method)
        buffer.extend(chunk)
    print(f"{method} {ident} {(time.monotonic() - start)*1000:.2f} ms")
    reply = json.loads(buffer)
    assert reply["id"] == ident and reply["jsonrpc"] == "2.0", reply
    return reply["result"]


def session(proc):
    hello = request(proc, 1, "initialize", protocolVersion="2025-06-18", capabilities={},
                    clientInfo={"name": "probe", "version": "1.0"})
    assert "tools" in hello["capabilities"]
    request(proc, None, "notifications/initialized")
    names = {tool["name"] for tool in request(proc, 2, "tools/list")["tools"]}
    assert names == {"spider_extract", "spider_compare", "spider_read"}
    schema = {"fields": [{"name":"title", "css":"p"}]}
    a, b = "<p>青 🐍</p>", "<p>日本</p>"
    result = request(proc, 3, "tools/call", name="spider_extract", arguments=dict(schema=schema, html=a))
    assert json.loads(result["content"][0]["text"])[0]["data"] == {"title":"青 🐍"}
    result = request(proc, 4, "tools/call", name="spider_compare", arguments=dict(schema=schema, before=a, after=b))
    assert json.loads(result["content"][0]["text"])["changes"][0]["after"] == "日本"
    result = request(proc, 5, "tools/call", name="spider_extract", arguments=dict(schema=schema, html=a, file="file"))
    assert result["isError"]
    bad = request(proc, 6, "tools/call", name="spider_read", arguments=dict(mode="bad", html=a))
    assert bad["isError"]
    read = request(proc, 7, "tools/call", name="spider_read", arguments=dict(mode="main_markdown", html=a))
    assert json.loads(read["content"][0]["text"]) == {"ok": True, "markdown": "青 🐍\n"}
    assert request(proc, 8, "ping") == {}
    proc.stdin.close()
    assert proc.wait(timeout=3) == 0 and not proc.stderr.read() and not proc.stdout.read()


if __name__ == "__main__":
    with subprocess.Popen([sys.argv[1], "mcp"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            session(proc)
        finally:
            if proc.poll() is None:
                proc.kill()
