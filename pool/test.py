#!/usr/bin/env python3
"""Check BSP1 against a loopback HTTPS origin. Run python3 pool/test.py ./spider-pool."""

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

    def respond(self, site, path):
        status, headers, data = 200, [], path.encode()
        if path == "/first":
            site.first.set()
            if not site.second.wait(4):
                status = 500
        elif path == "/second":
            if not site.first.wait(4):
                status = 500
        elif path == "/slow":
            site.release.wait(3)
        elif path == "/truncated":
            self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 20\r\n\r\nx")
            self.close_connection = True
            return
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


def request(urls, timeout=7000, limit=PAGE):
    return (f"BSP1 {len(urls)} {timeout} {limit}\n" + "".join(url + "\n" for url in urls)).encode()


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

        def run(*urls, **options):
            child.stdin.write(request(urls, **options))
            child.stdin.flush()
            return [frame(child.stdout) for _ in urls]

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
            assert headers["User-Agent"] == "BloodSpider/0.11.0"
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
    print("HTTPS pool checks passed")


if __name__ == "__main__":
    main()
