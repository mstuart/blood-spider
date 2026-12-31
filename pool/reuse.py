"""Check that the helper retains all 16 HTTP/1.1 connections across batches."""

from pathlib import Path
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool.test import ROBOTS, Fixture, tls_server, worker


class Wave(Fixture):
    def respond(self, site, path):
        # Require a full set of connections before releasing any of the first
        # 16 pages in each window. A fast reply cannot hide a missing socket.
        if path.startswith("/wave/") and int(path.split("/")[-1]) < 16:
            try:
                site.gate.wait(timeout=5)
            except threading.BrokenBarrierError:
                self.send_error(503)
                return
        super().respond(site, path)


def check(binary, site):
    site.gate = threading.Barrier(16)
    with worker(binary, CURL_CA_BUNDLE=site.ca) as run:
        assert run(site.url + "/robots.txt", limit=ROBOTS)[0][-1] == b"/robots.txt"
        for wave, (count, jobs) in enumerate(((16, None), (16, None), (17, 16), (16, 16))):
            paths = [f"/wave/{wave}/{i}" for i in range(count)]
            replies = run(*(site.url + path for path in paths), jobs=jobs)
            assert replies == [(200, b"", b"", b"", b"", path.encode()) for path in paths]
            # Count all peers since robots.txt, including previous waves.
            clients = {addr for _, addr, _ in site.clients}
            assert len(clients) == 16, f"used {len(clients)} connections after {wave + 1} windows"


if __name__ == "__main__":
    with tls_server(Wave) as local:
        check(str(Path(sys.argv[1]).resolve(strict=True)), local)
    print("Reused 16 HTTPS connections across fixed and refill windows")
