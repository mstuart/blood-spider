#!/usr/bin/env python3
"""Check BSP1, BSW1 and BSR1 against a loopback HTTPS origin. Run python3 pool/test.py ./spider-pool."""

import contextlib
import gzip
import http.server
import os
from pathlib import Path
import ssl
import struct
import subprocess
import sys
import tempfile
import threading

ROBOTS, PAGE = 524288, 2097152
FRAME = struct.Struct("<7I")
WIRE = gzip.compress(b"body with a newline\n\x00", mtime=0)
HEADERS = ["Content-Type", "Location", "Retry-After", "Content-Encoding"]


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 32


class Fixture(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, *args):
        pass

    def handle(self):
        try:
            super().handle()
        except (ConnectionError, ssl.SSLError):
            # Trust failures, deadlines, and body limits can close the connection.
            pass

    def do_GET(self):
        site = self.server
        path = self.path
        with site.lock:
            site.clients.append((path, self.client_address, self.headers))
        self.respond(site, path)

    def incomplete(self, status, stall=False):
        self.send_response(status)
        self.send_header("Retry-After", "30")
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", "20")
        self.end_headers()
        self.wfile.write(b"\x1f\x8b")
        self.close_connection = True
        if stall:
            self.server.release.wait(5)

    def respond(self, site, path):
        status, headers, data = 200, [], path.encode()
        if path == "/first":
            site.first.set()
            if not site.second.wait(4):
                status = 500
        elif path == "/second":
            if not site.first.wait(4):
                status = 500
        elif path == "/quick":
            if not site.first.wait(4):
                status = 500
        elif path == "/slow":
            site.release.wait(3)
        elif path == "/barrier":
            if not site.release.wait(5):
                status = 500
        elif path == "/backoff-body":
            self.wfile.write(b"HTTP/1.1 503 Busy\r\nRetry-After: 30\r\nContent-Length: 2\r\n\r\nx")
            site.first.set()
            site.release.wait(5)
            self.wfile.write(b"x")
            return
        elif path == "/free-slot":
            site.first.wait(3)
            site.release.wait(0.15)
        elif path == "/truncated":
            self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 20\r\n\r\nx")
            self.close_connection = True
            return
        elif path == "/incomplete":
            return self.incomplete(503)
        elif path == "/duplicate-retry":
            status, headers = 429, [("Retry-After", "30"), ("Retry-After", "1")]
        elif path == "/oversize-retry":
            status, headers, data = 503, [("Retry-After", "30")], b"x" * (ROBOTS + 1)
        elif path == "/redirect":
            status = 302
            headers = [("Location", "\t /unvisited \t"), ("Set-Cookie", "name=value")]
        elif path == "/gzip":
            self.wfile.write(b"HTTP/1.1 103 Early Hints\r\nLocation: /ignored\r\n\r\n")
            status, data = 503, WIRE
            headers = [("content-type", " text/html\t"), ("RETRY-AFTER", "\t1 "),
                       ("content-encoding", "gzip")]
        elif path == "/missing":
            status = 404
        elif path.startswith("/duplicate/"):
            key = HEADERS[int(path[-1])]
            headers = [(key, ""), (key.lower(), "x")]
        elif path.startswith("/oversize/"):
            headers = [(HEADERS[int(path[-1])], "x" * 8193)]
        elif path == "/space":
            headers = [("Location", "/a"), ("location ", "/b")]
        elif path == "/trailer":
            self.wfile.write(b"HTTP/1.1 200 OK\r\nLocation: /a\r\nTransfer-Encoding: chunked\r\n"
                             b"\r\n0\r\nLocation: /b\r\n\r\n")
            return
        elif path == "/boundary":
            headers = [("Location", "x" * 8192)]
        elif path.startswith("/sized/"):
            data = b"x" * int(path.split("/")[-1])
        elif path.startswith("/chunked/"):
            size = int(path.split("/")[-1])
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.write(f"{size:x}\r\n".encode() + b"x" * size + b"\r\n0\r\n\r\n")
            return
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)
        if path == "/second":
            site.second.set()


def certificate(directory):
    """Issue a temporary server certificate valid only for the IPv4 loopback address."""
    def openssl(*args):
        subprocess.run(["openssl", *args], cwd=directory, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    (directory / "ca.cnf").write_text(
        "[req]\ndistinguished_name=dn\nx509_extensions=root\n[dn]\n[root]\n"
        "basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign\n"
        "subjectKeyIdentifier=hash\n")
    (directory / "server.cnf").write_text(
        "basicConstraints=critical,CA:FALSE\nsubjectAltName=IP:127.0.0.1\n"
        "extendedKeyUsage=serverAuth\nkeyUsage=digitalSignature,keyEncipherment\n")
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-subj", "/CN=Spider test CA", "-config", "ca.cnf", "-keyout", "ca.key",
            "-out", "ca.pem")
    openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=127.0.0.1",
            "-keyout", "server.key", "-out", "server.csr")
    openssl("x509", "-req", "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
            "-set_serial", "2", "-days", "1", "-extfile", "server.cnf", "-out", "server.pem")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(directory / "server.pem", directory / "server.key")
    tls.set_alpn_protocols(["http/1.1"])
    return tls


@contextlib.contextmanager
def tls_server(handler=Fixture):
    with tempfile.TemporaryDirectory() as tmp, \
            Server(("127.0.0.1", 0), handler) as site:
        site.url = f"https://127.0.0.1:{site.server_port}"
        site.ca = str(Path(tmp) / "ca.pem")
        site.lock, site.clients = threading.Lock(), []
        site.first, site.second, site.release = (threading.Event() for _ in range(3))
        tls = certificate(Path(tmp))
        site.socket = tls.wrap_socket(site.socket, server_side=True, do_handshake_on_connect=False)
        thread = threading.Thread(target=site.serve_forever, daemon=True)
        thread.start()
        try:
            yield site
        finally:
            site.release.set()
            site.shutdown()
            thread.join()


def environment(**values):
    env = os.environ.copy()
    env.pop("CURL_CA_BUNDLE", None)
    env.pop("SSL_CERT_FILE", None)
    env.update(NO_PROXY="*", no_proxy="*", **values)
    return env


def request(urls, timeout=7000, limit=PAGE, jobs=None):
    window = "BSR1" if len(urls) > 16 else "BSW1"
    header = f"BSP1 {len(urls)} {timeout} {limit}" if jobs is None else f"{window} {len(urls)} {timeout} {limit} {jobs}"
    return (header + "\n" + "".join(url + "\n" for url in urls)).encode()


def frame(stream):
    code, status, *lengths = FRAME.unpack(stream.read(FRAME.size))
    if code:
        assert status == 0 and not any(lengths)
        return code
    assert all(n <= 8192 for n in lengths[:4]) and lengths[4] <= PAGE
    data = tuple(stream.read(n) for n in lengths)
    assert [len(part) for part in data] == lengths
    return (status, *data)


@contextlib.contextmanager
def worker(binary, **env):
    with subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, env=environment(**env)) as child:
        timer = threading.Timer(30, child.kill)
        timer.start()

        def run(*urls, after_first=None, **options):
            child.stdin.write(request(urls, **options))
            child.stdin.flush()
            replies = []
            for url in urls:
                replies.append(frame(child.stdout))
                if len(replies) == 1 and after_first:
                    after_first()
            return replies

        try:
            yield run
            child.stdin.close()
            assert child.wait(timeout=5) == 0
            assert child.stdout.read() == child.stderr.read() == b""
        finally:
            timer.cancel()
            if child.poll() is None:
                child.kill()


def check_transport(binary, site):
    url = site.url
    with worker(binary, CURL_CA_BUNDLE=site.ca) as run:
        def wave(*paths, **kwargs):
            return run(*(url + p for p in paths), **kwargs)

        assert wave("/redirect") == [(302, b"", b"/unvisited", b"", b"", b"/redirect")]
        assert wave("/gzip") == [(503, b"text/html", b"", b"1", b"gzip", WIRE)]
        clients = site.clients
        assert [p for p, _, _ in clients] == ["/redirect", "/gzip"]
        assert clients[0][1] == clients[1][1], "expected the same TLS socket across waves"
        for _, _, headers in clients:
            assert headers["User-Agent"] == "BloodSpider/0.58.0"
            assert headers["Accept-Encoding"] == "gzip, deflate"
            assert not headers.get("Cookie") and not headers.get("Authorization")

        # Both handlers must start before either can finish. Slot 1 replies first.
        assert wave("/first", "/second", "/missing") == [
            (200, b"", b"", b"", b"", b"/first"),
            (200, b"", b"", b"", b"", b"/second"),
            (404, b"", b"", b"", b"", b"/missing"),
        ]
        before = len(clients)
        rejected = [url.replace("https:", "http:") + "/", url + "/#",
                    url.replace("127.", "user:secret@127.") + "/",
                    url.replace("127.", "@127.") + "/", url + "/x y",
                    url.replace("127.0.0.1", "localhost") + "/",
                    "https://127.0.0.1:0/", "https://127.0.0.1:1/",
                    url + "/x\\y", "file:///private"]
        assert run(*rejected) == [4] * len(rejected)
        assert len(clients) == before
        assert wave("/truncated", "/ok") == [1, (200, b"", b"", b"", b"", b"/ok")]
        assert wave("/incomplete") == [(503, b"", b"", b"30", b"", b"")]
        assert wave("/duplicate-retry", "/oversize-retry", limit=ROBOTS) == [5, 3]
        assert wave("/slow", timeout=150) == [2]
        site.release.set()
        bad = [f"/{kind}/{i}" for kind in ("duplicate", "oversize") for i in range(4)]
        assert wave(*bad) == [5] * len(bad)
        assert all(code in (4, 5) for code in wave("/space", "/trailer"))
        assert wave("/boundary")[0][2] == b"x" * 8192
        for limit in (ROBOTS, PAGE):
            for method in ("sized", "chunked"):
                allowed, oversized = wave(f"/{method}/{limit}", f"/{method}/{limit + 1}", limit=limit)
                assert allowed[-1] == b"x" * limit and oversized == 3
        paths = [f"/ok/{i}" for i in range(16)]
        assert [item[-1] for item in wave(*paths, timeout=120000)] == [p.encode() for p in paths]
        longest = "/" + "x" * (8191 - len(url))
        assert wave(longest)[0][-1] == longest.encode()


def check_window(binary, site):
    url = site.url
    site.clients.clear()
    site.first.clear()
    site.second.clear()
    site.release.clear()
    with worker(binary, CURL_CA_BUNDLE=site.ca) as run:
        assert run(url + "/robots.txt", limit=ROBOTS)[0][-1] == b"/robots.txt"
        # /first waits for /second, which can only start when /quick frees
        # its connection. A fixed batch of two would time out at this gate.
        paths = ["/first", "/quick", "/second"] + [f"/page/{i}?name=x" for i in range(13)]
        results = run(*(url + path for path in paths), jobs=2)
        assert results == [(200, b"", b"", b"", b"", path.encode()) for path in paths]
        peers = {path: peer for path, peer, _ in site.clients}
        assert len(site.clients) == len(peers) == 17 and len(set(peers.values())) == 2
        assert peers["/quick"] == peers["/second"] != peers["/first"]
        # The queued request gets its own deadline after /slow times out.
        assert run(url + "/slow", url + "/ok", jobs=1, timeout=250) == [
            2, (200, b"", b"", b"", b"", b"/ok")]
        site.release.set()
        # Reuse the same slots with rejected URLs, errors, and new headers.
        assert run(url + "/redirect", "https://127.0.0.1:1/", url + "/duplicate/0", jobs=1) == [
            (302, b"", b"/unvisited", b"", b"", b"/redirect"), 4, 5]
        paths = ["/clean", "/again", "/empty"]
        assert run(*(url + path for path in paths), jobs=4) == [
            (200, b"", b"", b"", b"", path.encode()) for path in paths]
        assert run(url + "/sized/524289", limit=ROBOTS) == [3]
        assert run(url + "/sized/524289")[0][-1] == b"x" * 524289
    # A 503 with Retry-After stops the window before any later GET can start.
    site.clients.clear()
    data = request([url + "/gzip", url + "/forbidden"], jobs=1)
    proc = subprocess.run([binary], input=data, env=environment(CURL_CA_BUNDLE=site.ca),
                          capture_output=True, timeout=5)
    assert proc.returncode == 1 and proc.stdout == proc.stderr == b""
    assert [path for path, _, _ in site.clients] == ["/gzip"]


def check_refill(binary, site):
    url = site.url
    site.clients.clear()
    site.release.clear()
    with worker(binary, CURL_CA_BUNDLE=site.ca, SPIDER_POOL_MEMFD="1") as run:
        assert run(url + "/robots.txt", limit=ROBOTS)[0][-1] == b"/robots.txt"
        # The second response cannot finish until the parent sees the first.
        paths = ["/prefix", "/barrier"] + [f"/page/{i}" for i in range(62)]
        replies = run(*(url + path for path in paths), jobs=4, after_first=site.release.set)
        assert replies == [(200, b"", b"", b"", b"", path.encode()) for path in paths]
        # A full 32 MiB fits. Even flushed bytes count against this window.
        bodies = [url + f"/sized/{PAGE}"] * 16
        results = run(*bodies, url + "/sized/1", jobs=1)
        assert results[-1] == 3 and all(item[-1] == b"x" * PAGE for item in results[:-1])
        assert run(url + "/again")[0][-1] == b"/again"

    # A helper can have flushed a prefix when a later backoff ends the exchange.
    site.clients.clear()
    paths = ["/first-ok", "/gzip"] + ["/forbidden"] * 15
    proc = subprocess.run([binary], input=request([url + p for p in paths], jobs=1),
                          env=environment(CURL_CA_BUNDLE=site.ca), capture_output=True, timeout=5)
    assert proc.returncode == 1 and not proc.stderr
    assert proc.stdout == FRAME.pack(0, 200, 0, 0, 0, 0, 9) + b"/first-ok"
    assert [path for path, _, _ in site.clients] == paths[:2]

    # Backoff must also stop refills before the server finishes its body.
    site.clients.clear()
    site.first.clear()
    site.release.clear()
    paths = ["/backoff-body", "/free-slot"] + ["/forbidden"] * 15
    try:
        # Warm the TLS connection as the CLI does, so the first request does
        # not hold the second one behind protocol negotiation.
        data = request([url + "/robots.txt"], limit=ROBOTS) + request([url + p for p in paths], jobs=2)
        proc = subprocess.run([binary], input=data, env=environment(CURL_CA_BUNDLE=site.ca),
                              capture_output=True, timeout=4)
        assert proc.returncode == 1 and not proc.stderr
        assert proc.stdout == FRAME.pack(0, 200, 0, 0, 0, 0, 11) + b"/robots.txt"
        assert sorted(path for path, _, _ in site.clients) == paths[:2] + ["/robots.txt"]
    finally:
        site.release.set()


def check_tls(binary, site):
    url = site.url + "/tls"
    with worker(binary) as run:
        assert run(url) == [4], "untrusted chain"
    with worker(binary, SSL_CERT_FILE=site.ca) as run:
        assert run(url.replace("127.0.0.1", "localhost")) == [4], "wrong host"
    assert not site.clients
    with worker(binary, SSL_CERT_FILE=site.ca) as run:
        assert run(url)[0][0] == 200


def check_framing(binary, site):
    good = b"BSP1 1 1000 524288\n"
    malformed = [b"BSP2 1 1000 524288\n", b"BSP1 0 1000 524288\n", b"BSP1 17 1 524288\n",
                 b"BSP1 1 0 524288\n", b"BSP1 1 120001 524288\n", b"BSP1 1 1 2097153\n",
                 b"BSP1 +1 1 524288\n", b"BSP1 1 1 524288 x\n", b"BSP1 1 1 524288",
                 good + b"\n", good + b"x" * 8193 + b"\n", good + b"x\x00y\n",
                 good + b"x\r\n", good + b"x", request([site.url + "/ok", "x"])[:-1]]
    for header in ("BSR1 16 1 2097152 4", "BSR1 65 1 2097152 4", "BSR1 17 1 2097152 17",
                   "BSR1 17 1 524288 4", "BSW1 17 1 2097152 4", "BSW1 1 1 2097152", "BSW1 1 1 2097152 0", "BSW1 1 1 2097152 17",
                   "BSW1 1 1 524288 1", "BSW1 1 1 2097152 2 x", "BSP1 1 1 2097152 1"):
        malformed.append(f"{header}\n{site.url}/invalid\n".encode())
    malformed.append(request([site.url + "/ok", site.url + "/bad"], jobs=1)[:-1])
    for data in malformed:
        proc = subprocess.run([binary], input=data, env=environment(CURL_CA_BUNDLE=site.ca),
                              capture_output=True, timeout=5)
        assert proc.returncode == 1 and proc.stdout == proc.stderr == b""
    assert not site.clients


def main():
    binary = str(Path(sys.argv[1]).resolve(strict=True))
    with tls_server() as site:
        check_framing(binary, site)
        check_tls(binary, site)
        site.clients.clear()
        check_transport(binary, site)
        check_window(binary, site)
        check_refill(binary, site)
    print("HTTPS pool checks passed")


if __name__ == "__main__":
    main()
