"""Serve the field benchmark's pages with additional uncompressed body bytes on loopback."""

import asyncio
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import sys
import threading
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "field"))
import network


def documents(count, extra):
    pages = network.fixture(count)
    for path in pages:
        if path != "/":
            pages[path] += b"x" * extra
    return pages


def responses(pages):
    wires = {}
    for path, body in {**pages, network.ROBOTS: b"User-agent: *\nDisallow: /private\n"}.items():
        content = "text/plain" if path == network.ROBOTS else "text/html"
        headers = f"HTTP/1.1 200 OK\r\nContent-Type: {content}\r\nContent-Length: {len(body)}\r\n\r\n"
        wires[path] = headers.encode() + body
    return wires


def digest(pages):
    result = sha256()
    for path, response in responses(pages).items():
        result.update(path.encode() + b"\n")
        result.update(response)
    return result.hexdigest()


@contextmanager
def origin(scheme, tls, pages):
    loop = asyncio.new_event_loop()
    site = SimpleNamespace(pages=pages, clients=[])
    wire = responses(pages)

    async def handle(reader, writer):
        try:
            while True:
                head = await reader.readuntil(b"\r\n\r\n")
                method, path, version = head.split(b"\r\n", 1)[0].decode().split()
                site.clients.append((path, writer.get_extra_info("peername")))
                if method != "GET" or version != "HTTP/1.1" or path not in wire:
                    return
                writer.write(wire[path])
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    server = loop.run_until_complete(asyncio.start_server(
        handle, "127.0.0.1", 0, ssl=tls if scheme == "https" else None
    ))
    site.url = f"{scheme}://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    try:
        yield site
    finally:
        async def stop():
            server.close()
            await server.wait_closed()
            pending = asyncio.all_tasks() - {asyncio.current_task()}
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

        asyncio.run_coroutine_threadsafe(stop(), loop).result()
        loop.call_soon_threadsafe(loop.stop)
        thread.join()
        loop.close()
