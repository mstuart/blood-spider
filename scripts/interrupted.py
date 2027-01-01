"""Keep partial-response tests separate from the archived benchmark server."""

from pool.test import ROBOTS, Fixture, tls_server, worker


class InterruptedReply:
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


class RetryFixture(InterruptedReply, Fixture):
    def respond(self, site, path):
        if path == "/incomplete":
            return self.incomplete(503)
        if path == "/duplicate-retry":
            self.send_response(429)
            self.send_header("Retry-After", "30")
            self.send_header("Retry-After", "1")
            data = path.encode()
        elif path == "/oversize-retry":
            self.send_response(503)
            self.send_header("Retry-After", "30")
            data = b"x" * (ROBOTS + 1)
        else:
            return super().respond(site, path)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def check_interrupted(pool):
    with tls_server(RetryFixture) as site, worker(str(pool), CURL_CA_BUNDLE=site.ca) as run:
        assert run(site.url + "/incomplete") == [(503, b"", b"", b"30", b"", b"")]
        assert run(site.url + "/duplicate-retry", site.url + "/oversize-retry", limit=ROBOTS) == [5, 3]
