#!/usr/bin/env python3
"""Require HTTP/2 multiplexing over one loopback TLS connection."""

from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool.test import certificate, worker


SERVER = """
const fs = require("node:fs")
const http2 = require("node:http2")
const server = http2.createSecureServer({
  key: fs.readFileSync("server.key"),
  cert: fs.readFileSync("server.pem"),
  allowHTTP1: false,
})
const streams = []
let first, cold
server.on("unknownProtocol", socket => socket.destroy())
server.on("stream", (stream, headers) => {
  const path = headers[":path"]
  if (path === "/robots.txt") {
    first = stream.session
    stream.end(first.alpnProtocol)
    return
  }
  const fresh = path.startsWith("/cold/")
  if (fresh && !cold) cold = stream.session
  if (stream.session !== (fresh ? cold : first)) {
    stream.respond({ ":status": 421 })
    stream.end()
    return
  }
  streams.push([stream, path])
  if (path.startsWith("/window/") || path.startsWith("/refill/")) {
    // Require four concurrent streams, then hold the first while the other
    // three slots refill. Only the last stream can release the first.
    if (streams.length < 4) return
    if (!streams.some(([, url]) => url === "/window/15" || url === "/refill/63")) {
      for (const [pending, url] of streams.splice(1).reverse()) pending.end(url)
      return
    }
  } else if (streams.length < 16) {
    return
  }
  for (const [pending, url] of streams.splice(0).reverse()) pending.end(url)
})
server.listen(0, "127.0.0.1", () => console.log(server.address().port))
"""


def main():
    binary = str(Path(sys.argv[1]).resolve(strict=True))
    with tempfile.TemporaryDirectory() as tmp:
        certificate(Path(tmp))
        with subprocess.Popen(["node", "-e", SERVER], cwd=tmp, stdout=subprocess.PIPE) as server:
            try:
                port = int(server.stdout.readline())
                origin = f"https://127.0.0.1:{port}"
                with worker(binary, CURL_CA_BUNDLE=str(Path(tmp) / "ca.pem")) as run:
                    assert run(origin + "/robots.txt") == [(200, b"", b"", b"", b"", b"h2")], \
                        "the worker must negotiate HTTP/2"
                    for name, jobs, count in (("page", None, 16), ("window", 4, 16), ("refill", 4, 64)):
                        paths = [f"/{name}/{i}" for i in range(count)]
                        results = run(*(origin + path for path in paths), jobs=jobs)
                        assert results == [(200, b"", b"", b"", b"", path.encode()) for path in paths], results
                # Even without a warm connection, wait for the first ALPN result.
                with worker(binary, CURL_CA_BUNDLE=str(Path(tmp) / "ca.pem")) as run:
                    paths = [f"/cold/{i}" for i in range(16)]
                    results = run(*(origin + path for path in paths))
                    assert results == [(200, b"", b"", b"", b"", path.encode()) for path in paths], results
            finally:
                server.terminate()
    print("Verified 16 concurrent HTTP/2 streams on one reused TLS connection")


if __name__ == "__main__":
    main()
