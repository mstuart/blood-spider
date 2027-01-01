"""Check all 16 HTTPS slots at once against a single event loop."""

import asyncio
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test import FRAME, certificate, environment, frame, request


async def full_wave(binary, directory):
    # The listener uses one event loop. A request per server thread can
    # exhaust process slots before we exercise the largest supported wave.
    accepted = asyncio.Queue()
    server = await asyncio.start_server(
        lambda r, w: accepted.put_nowait((r, w)),
        "127.0.0.1", 0, ssl=certificate(directory), backlog=32,
    )
    async with server:
        port = server.sockets[0].getsockname()[1]
        paths = [f"/ok/{i}" for i in range(16)]
        urls = [f"https://127.0.0.1:{port}{path}" for path in paths]
        child = await asyncio.create_subprocess_exec(
            binary, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, env=environment(CURL_CA_BUNDLE=str(directory / "ca.pem")),
        )
        connections = {}
        try:
            # Match a crawl. The first reply establishes HTTP/1.1 before the wave.
            child.stdin.write(request([f"https://127.0.0.1:{port}/robots.txt"]))
            await child.stdin.drain()
            first = await accepted.get()
            headers = await first[0].readuntil(b"\r\n\r\n")
            assert headers.startswith(b"GET /robots.txt HTTP/1.1\r\n")
            first[1].write(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n")
            await first[1].drain()
            assert await child.stdout.readexactly(FRAME.size) == FRAME.pack(0, 200, 0, 0, 0, 0, 0)
            accepted.put_nowait(first)
            child.stdin.write(request(urls, timeout=20000))
            await child.stdin.drain()
            # No page reply can free a slot until all requests arrive. A worker
            # that silently splits the wave into smaller groups must fail.
            for _ in paths:
                reader, writer = await accepted.get()
                headers = await reader.readuntil(b"\r\n\r\n")
                method, path, proto = headers.split(b"\r\n", 1)[0].decode("ascii").split()
                assert method == "GET" and proto == "HTTP/1.1"
                assert path in paths and path not in connections
                connections[path] = writer

            for path in reversed(paths):
                writer = connections[path]
                writer.write(f"HTTP/1.1 200 OK\r\nContent-Length: {len(path)}\r\n\r\n{path}".encode())
                await writer.drain()
            child.stdin.close()
            output, errors = await child.communicate()
            assert child.returncode == 0 and not errors, errors
            stream = io.BytesIO(output)
            for path in paths:
                assert frame(stream) == (200, b"", b"", b"", b"", path.encode()), path
            assert not stream.read() and accepted.empty()
        finally:
            for writer in connections.values():
                writer.close()
            if child.returncode is None:
                child.kill()
                await child.wait()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check = full_wave(str(Path(sys.argv[1]).resolve(strict=True)), Path(tmp))
        asyncio.run(asyncio.wait_for(check, timeout=25))
    print("All 16 page requests arrived before the first page reply. Responses preserved input order.")
