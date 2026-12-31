#!/usr/bin/env python3
"""Local dashboard, metrics collector, pressure and export checks."""

import json
import select
import signal
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
)

ROOT = Path(__file__).resolve().parents[1]
CLI = [sys.executable, "-m", "spider_ops"]
FIELDS = {"pending", "leased", "succeeded", "failed", "memory_percent", "cpu_percent", "pressure_percent"}
SECRET = "private-token"
STATUS = {"pending": 8, "leased": 3, "succeeded": 12, "failed": 1}
PAGE = {
    "id": 1,
    "url": f"https://example.org/?key={SECRET}",
    "status": 200,
    "values": ["Field Notes"],
    "error": "",
    "redirect": "",
    "links": [],
}


def invoke(binary, mode, folder, *flags, code=0):
    proc = subprocess.run(
        [*CLI, mode, folder, "--spider", binary, *flags],
        capture_output=True,
        check=False,
        cwd=ROOT,
        timeout=15,
    )
    assert proc.returncode == code, (mode, proc.returncode, proc.stderr[:300])
    assert SECRET.encode() not in proc.stderr
    if mode != "export":
        assert SECRET.encode() not in proc.stdout
    return [json.loads(line) for line in proc.stdout.splitlines()]


@contextmanager
def dashboard(binary, folder):
    proc = subprocess.Popen(
        [*CLI, "serve", folder, "--spider", binary, "--port", "0", "--interval", "1"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=ROOT,
    )
    try:
        assert select.select([proc.stdout], [], [], 10)[0]
        address = urlsplit(proc.stdout.readline().decode().strip())
        assert address.hostname == "127.0.0.1" and address.port
        yield address
    finally:
        proc.send_signal(signal.SIGINT)
        output, errors = proc.communicate(timeout=10)
        assert SECRET.encode() not in output + errors


def web(binary, folder):
    def get(path, status=200, hosts=None, method="GET", headers=None):
        client = HTTPConnection(address.hostname, address.port, timeout=5)
        try:
            client.putrequest(method, path, skip_host=True)
            for host in [address.netloc] if hosts is None else hosts:
                client.putheader("Host", host)
            for key, value in (headers or {}).items():
                client.putheader(key, value)
            client.endheaders()
            response = client.getresponse()
            assert response.status == status, (path, response.status)
            data = response.read()
            assert SECRET.encode() not in data
            if status == 200:
                assert response.headers["Cache-Control"] == "no-store"
                assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
                assert "Access-Control-Allow-Origin" not in response.headers
            return data
        finally:
            client.close()

    with dashboard(binary, folder) as address:
        assert b"Crawl progress" in get("/")
        assert b"fetch(" in get("/dashboard.js")
        assert b"@media" in get("/dashboard.css")
        sample = json.loads(get("/status"))
        assert set(sample) == FIELDS | {"timestamp"} and sample["leased"] == 3
        metrics = get("/metrics").decode()
        for key in FIELDS:
            assert f"# TYPE blood_spider_{key} gauge" in metrics
        assert "blood_spider_pending 8\n" in metrics
        get("/status", 403, hosts=[])
        get("/metrics", 403, hosts=["example.org"])
        get("/status", 403, hosts=[address.netloc, address.netloc])
        get("/", 403, headers={"Origin": "https://example.org"})
        get("/", 403, headers={"Sec-Fetch-Site": "cross-site"})
        get("/status", 501, method="POST")
        get("/../frontier.db", 404)
        get("/?key=" + SECRET, 404)
        (folder / "status").write_text(json.dumps(dict(STATUS, succeeded=25)))
        deadline = time.monotonic() + 5
        while json.loads(get("/status"))["succeeded"] != 25:
            assert time.monotonic() < deadline
            time.sleep(0.2)


def telemetry(binary, folder):
    requests = []

    class Collector(BaseHTTPRequestHandler):
        def do_POST(self):
            data = self.rfile.read(int(self.headers["Content-Length"]))
            requests.append((self.path, self.headers["Content-Type"], data))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Collector) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            args = ["--otlp", f"http://127.0.0.1:{server.server_port}/v1/metrics"]
            (sample,) = invoke(binary, "monitor", folder, "--once", *args)
        finally:
            server.shutdown()
            thread.join()
    ((path, mime, data),) = requests
    assert path == "/v1/metrics" and mime == "application/x-protobuf" and SECRET.encode() not in data
    msg = ExportMetricsServiceRequest.FromString(data)
    (scope,) = msg.resource_metrics[0].scope_metrics
    gauges = {m.name: m.gauge.data_points[0].as_int for m in scope.metrics}
    assert gauges == {"blood_spider_" + key: sample[key] for key in FIELDS}
    invoke(binary, "monitor", folder, "--once", "--otlp", "http://example.org/v1/metrics", code=2)


def pressure(binary, folder):
    path = folder / "pressure"
    for _ in range(2):
        (sample,) = invoke(binary, "monitor", folder, "--once", "--pressure", path)
        assert sample["pressure_percent"] == max(sample["cpu_percent"], sample["memory_percent"])
        assert path.read_text() == str(sample["pressure_percent"]) and 0 <= int(path.read_text()) <= 100
        assert path.stat().st_mode & 0o777 == 0o600
    link = folder / "link"
    link.symlink_to(path)
    for target in [link, folder / "frontier.db", folder / "status"]:
        invoke(binary, "monitor", folder, "--once", "--pressure", target, code=2)
    assert link.is_symlink() and json.loads((folder / "status").read_text()) == STATUS
    invoke(binary, "monitor", folder, "--interval", "0", code=2)


def plugins(binary, folder):
    first = folder / "first.py"
    first.write_text("""async def process(data, source, key):
    if key == '1':
        assert source == data['url']
        return {'text': data['values'][0]}
    return None
""")
    last = folder / "last.py"
    last.write_text("""async def process(data, source, key):
    return {'title': data['text'].upper(), 'id': key}
""")
    args = ["--plugin", first, "--plugin", last]
    assert invoke(binary, "export", folder, *args) == [{"title": "FIELD NOTES", "id": "1"}]
    for body in [
        "def process(*args): pass",
        "async def process(*args): return 7",
        f"async def process(*args): raise ValueError('{SECRET}')",
    ]:
        last.write_text(body)
        assert invoke(binary, "export", folder, *args, code=2) == []


def simulated(folder):
    binary = folder / "fixture"
    binary.write_text("""#!/usr/bin/env python3
import pathlib, sys
assert sys.argv[1] == 'frontier'
sys.stdout.buffer.write((pathlib.Path(sys.argv[3]) / sys.argv[2]).read_bytes())
""")
    binary.chmod(0o700)
    status = folder / "status"
    status.write_text(json.dumps(STATUS))
    values = folder / "export"
    line = json.dumps(PAGE) + "\n"
    values.write_text(line + json.dumps(dict(PAGE, id=2)) + "\n")
    pressure(binary, folder)
    plugins(binary, folder)
    web(binary, folder)
    telemetry(binary, folder)
    for bad in [dict(STATUS, leased=99), dict(STATUS, url=SECRET), dict(STATUS, pending=True)]:
        status.write_text(json.dumps(bad))
        assert invoke(binary, "monitor", folder, "--once", code=2) == []
    for bad in [line.strip(), "x" * 1048580 + "\n", '{"id":1}\n']:
        values.write_text(bad)
        assert invoke(binary, "export", folder, code=2) == []
    redirect = dict(PAGE, status=301, values=[], redirect="https://example.org/to")
    for invalid in [
        dict(redirect, redirect=42),
        dict(redirect, status=200),
        dict(redirect, values=["invalid"]),
        dict(redirect, redirect="https://other.invalid/"),
        dict(redirect, redirect=""),
        dict(redirect, error="conflicting"),
        dict(PAGE, error="failed"),
    ]:
        values.write_text(json.dumps(invalid) + "\n")
        assert invoke(binary, "export", folder, code=2) == []
    values.write_text(line * 2)
    assert invoke(binary, "export", folder, code=2) == [PAGE]


def native(binary, folder):
    queue = folder / "queue"

    def run(action, payload=None, *flags):
        data = subprocess.check_output([binary, "frontier", action, queue, *flags], input=payload, timeout=10)
        return json.loads(data) if data else None

    run("enqueue", (PAGE["url"] + "\n").encode())
    pressure_file = folder / "native-pressure"
    (sample,) = invoke(binary, "monitor", queue, "--once", "--pressure", pressure_file)
    assert sample["pending"] == 1 and sample["leased"] == 0
    lease = run("claim", None, "--jobs", "4", "--adaptive", "--pressure", pressure_file)
    (sample,) = invoke(binary, "monitor", queue, "--once")
    assert sample["pending"] == sample["leased"] == 1
    reply = {"lease": lease, "elapsed_ms": 1, "delay_ms": 0, "pages": [PAGE]}
    run("complete", json.dumps(reply).encode())
    (sample,) = invoke(binary, "monitor", queue, "--once")
    assert sample["succeeded"] == 1 and sample["pending"] == sample["leased"] == 0
    assert invoke(binary, "export", queue) == [PAGE]
    # Complete a redirect without following it. The target remains a queue item.
    run("enqueue", b"https://example.org/from\n")
    lease = run("claim")
    redirect = dict(
        PAGE,
        id=lease["items"][0]["id"],
        url="https://example.org/from",
        status=307,
        values=[],
        redirect="https://example.org/to",
    )
    reply.update(lease=lease, pages=[redirect])
    run("complete", json.dumps(reply).encode())
    assert invoke(binary, "export", queue) == [PAGE, redirect]
    assert run("status")["pending"] == 1
    plugins(binary, queue)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix=SECRET) as temp:
        simulated(Path(temp))
        native(Path(sys.argv[1]).resolve(), Path(temp))
    print("Frontier dashboard, pressure, telemetry and streaming plugin checks passed")
