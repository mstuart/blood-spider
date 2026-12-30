#!/usr/bin/env python3
"""Run python3 scripts/request.py ./spider against a temporary local HTTP service."""
from collections import Counter
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlsplit


class Service(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self):
        url = urlsplit(self.path)
        hits = self.server.hits
        hits[url.path] += 1
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.headers.get_content_type() == "multipart/form-data":
            message = BytesParser(policy=default).parsebytes(
                f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode() + raw)
            body = [dict(name=part.get_param("name", header="content-disposition"),
                         filename=part.get_filename(), media=part.get_content_type(),
                         data=part.get_payload(decode=True).hex()) for part in message.iter_parts()]
        else:
            body = raw.decode()
        request = dict(method=self.command, accept=self.headers.get("Accept"),
                       query=parse_qs(url.query), cookie=self.headers.get("Cookie"),
                       token=self.headers.get("X-Token"), media=self.headers.get("Content-Type"),
                       body=body)
        self.server.requests.append((url.path, request))
        code = 200
        content = json.dumps(request, ensure_ascii=False).encode()
        headers = {}
        if url.path == "/robots.txt":
            content = b"User-agent: BloodSpider\nDisallow: /private"
        elif url.path in ("/jump", "/locked", "/elsewhere", "/resend", "/loop"):
            code = 307 if url.path in ("/resend", "/elsewhere", "/locked") else 303
            headers["Location"] = {
                "/jump": "/echo", "/locked": "/private", "/loop": "/loop",
                "/resend": "/echo", "/elsewhere": self.server.other,
            }[url.path]
        elif url.path == "/cookie":
            headers["Set-Cookie"] = "session=test; HttpOnly; Path=/"
        elif url.path == "/missing":
            code = 404
            content = "404\nMissing page\n青".encode()
        elif url.path == "/busy" and hits[url.path] == 1:
            code = 503
        elif url.path == "/write":
            code = 503
        elif url.path == "/slow":
            time.sleep(0.3)
        elif url.path == "/large":
            content = b"a" * 1048576
        self.send_response(code)
        self.send_header("X-Item", "one")
        self.send_header("X-Item", "two")
        self.send_header("Content-Length", str(len(content)))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(content)
            except (BrokenPipeError, ConnectionResetError):
                pass

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = respond


def exercise(host, other, work):
    base = "http://127.0.0.1:%d" % host.server_port
    host.other = "http://127.0.0.1:%d/offsite" % other.server_port
    plan = work / "plan.json"
    jar = work / "session.txt"

    def run(path="/echo", error=None, **options):
        plan.write_text(json.dumps(dict(url=base + path, delay_ms=0, **options)))
        proc = subprocess.run([sys.argv[1], "request", plan], capture_output=True, timeout=8,
                              env=dict(os.environ, NO_PROXY="*", no_proxy="*"))
        if error:
            assert proc.returncode == 2 and error.encode() in proc.stderr and not proc.stdout, proc
            assert b"sensitive" not in proc.stderr and base.encode() not in proc.stderr
            return
        assert proc.returncode == 0 and not proc.stderr, proc
        assert proc.stdout.endswith(b"\n")
        result = json.loads(proc.stdout)
        assert result["headers"]["x-item"] == ["one", "two"]
        assert "set-cookie" not in result["headers"]
        return result

    echo = run("/echo?all=yes", headers={"Accept": "application/json", "X-Token": 'sensitive"\\'},
               params={"name": "A & B+青"})
    message = json.loads(echo["text"])
    assert message["query"] == {"all": ["yes"], "name": ["A & B+青"]}
    assert message["accept"] == "application/json" and message["token"] == 'sensitive"\\'
    for method, key, value in [
            ("POST", "json", {"hello": ["青", None, 4]}),
            ("PUT", "form", {"xyz": "A+B & C", "other": "青"}),
            ("PATCH", "text", '@/etc/example\n"\\\nurl = "ignored"\r\n\t!'),
            ("DELETE", "text", "remove")]:
        result = run(method=method, **{key: value})
        msg = json.loads(result["text"])
        assert msg["method"] == result["method"] == method
        if key == "json":
            assert json.loads(msg["body"]) == value and msg["media"] == "application/json"
        elif key == "form":
            assert parse_qs(msg["body"]) == {k: [v] for k, v in value.items()}
        else:
            assert msg["body"] == value
    assert run(method="HEAD")["text"] == ""
    run("/cookie", cookies=str(jar), method="HEAD")
    assert jar.is_file() and (os.name == "nt" or jar.stat().st_mode & 0o077 == 0)
    assert json.loads(run(cookies=str(jar))["text"])["cookie"] == "session=test"
    assert all(not item["cookie"] and not item["token"]
               for path, item in host.requests if path == "/robots.txt")
    missing = run("/missing")
    assert missing["status"] == 404 and missing["text"] == "404\nMissing page\n青"
    assert run("/jump", follow_redirects=False)["status"] == 303
    assert run("/jump", method="POST")["status"] == 303
    jump = run("/jump", method="POST", text="input", follow_redirects=True)
    assert jump["method"] == "GET" and jump["redirects"] == 1 and jump["url"] == base + "/echo"
    assert not json.loads(jump["text"])["body"]
    resend = run("/resend", method="PUT", text="input", follow_redirects=True)
    assert json.loads(resend["text"])["body"] == "input" and resend["method"] == "PUT"
    run("/loop", error="Redirect", max_redirects=1)
    assert host.hits["/loop"] == 2
    run("/private", error="Robots", method="POST")
    run("/locked", error="Robots")
    run("/elsewhere", error="Redirect")
    assert not host.hits["/private"] and not other.hits
    assert run("/busy", retries=1)["status"] == 200 and host.hits["/busy"] == 2
    assert run("/write", retries=5, method="POST")["status"] == 503 and host.hits["/write"] == 1
    binary = work / "sensitive, @sample.bin"
    payload = b'BloodSpiderBoundary-0-\r\nurl = "unused"\r\n' + bytes(range(256)) * 300
    binary.write_bytes(payload)
    empty = work / "empty.txt"
    empty.write_bytes(b"")
    parts = [dict(name="title", text="@local\n青"),
             dict(name="file", path=str(binary), filename="sample.bin"),
             dict(name="file", path=str(empty), content_type="text/plain")]
    upload = dict(method="POST", multipart=parts, follow_redirects=True)
    result = run("/resend", headers={"X-Token": "sensitive"}, **upload)
    msg = json.loads(result["text"])
    assert msg["method"] == "POST" and msg["token"] == "sensitive"
    assert msg["body"] == [
        dict(name="title", filename=None, media="text/plain", data="@local\n青".encode().hex()),
        dict(name="file", filename="sample.bin", media="application/octet-stream", data=payload.hex()),
        dict(name="file", filename="empty.txt", media="text/plain", data=""),
    ]
    after = json.loads(run("/jump", **upload)["text"])
    assert after["method"] == "GET" and not after["body"] and not after["media"]
    run("/private", error="Robots", **upload)
    run("/locked", error="Robots", **upload)
    run("/elsewhere", error="Redirect", **upload)
    assert not host.hits["/private"] and not other.hits
    assert run("/write", retries=5, **upload)["status"] == 503 and host.hits["/write"] == 2
    assert all(not item["body"] for path, item in host.requests if path == "/robots.txt")
    assert len(run("/large")["text"]) == 1048576
    run("/large", max_bytes=128, error="Limit")
    run("/slow", timeout_ms=100, retries=0, error="Timeout")
    before = host.hits.copy()
    for options in [dict(method="GET", text="sensitive"), dict(method="CONNECT"),
                    dict(method="patch", form={}, json=None), dict(method="post", text="\0"),
                    dict(headers={"Host": "invalid"}), dict(headers={"X-Key": "sensitive\r\nOther: a"}),
                    dict(headers={"X-Test": "ok", "x-test": "ok"}), dict(retries=7),
                    dict(timeout_ms=0), dict(extra=1), dict(max_bytes=2097153)]:
        run(error="Options", **options)
    for options in [dict(method="HEAD", multipart=parts), dict(method="POST", multipart=[]),
                    dict(method="PUT", multipart=parts, json={}),
                    dict(method="POST", multipart=parts, headers={"Content-Type": "text/plain"})]:
        run(error="Options", **options)
    for bad in [dict(name="file", filename="bad\nname", path=str(empty)),
                dict(name="file", filename="../name", path=str(empty)),
                dict(name="file", content_type="text/plain\r\nExtra: x", path=str(empty)),
                dict(name="a", path=str(empty), text="conflict"),
                dict(name="a", path=str(work / "sensitive-missing")),
                dict(name="a", path=str(work), filename="directory")]:
        run(error="Options", method="POST", multipart=[bad])
    if os.name == "posix":
        alias = work / "alias"
        alias.symlink_to(empty)
        run(error="Options", method="POST", multipart=[dict(name="file", path=str(alias))])
    binary.write_bytes(b"a" * 1048576)
    run(error="Limit", method="POST", multipart=[parts[1]])
    binary.write_bytes(b"a" * 1048577)
    run(error="Options", method="POST", multipart=[parts[1]])
    plan.chmod(0o600)
    run(error="Cookies", cookies=str(plan))
    assert before == host.hits


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Service) as host, \
            ThreadingHTTPServer(("127.0.0.1", 0), Service) as other, \
            tempfile.TemporaryDirectory() as tmp:
        for server in (host, other):
            server.hits = Counter()
            server.requests = []
            threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            exercise(host, other, Path(tmp))
        finally:
            host.shutdown()
            other.shutdown()
    print("HTTP request checks passed")
