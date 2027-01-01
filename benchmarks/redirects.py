"""Count GETs on synthetic redirect chains. Run with aiohttp and --spider ./spider."""

import argparse
import asyncio
import json
from pathlib import Path
import subprocess
import sys

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from network import KeepAlive, server


async def peer(origin, path):
    async with aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar(),
                                     timeout=aiohttp.ClientTimeout(total=8)) as client:
        async with client.get(origin + "/robots.txt") as response:
            assert response.status == 200 and await response.text() == "User-Agent: *\nDisallow: /blocked\n"
        try:
            # aiohttp raises on receiving redirect number six, following five.
            async with client.get(origin + path, max_redirects=6) as response:
                assert response.status == 200
                return await response.text()
        except aiohttp.TooManyRedirects:
            return None


def spider(binary, url):
    run = subprocess.run([binary, "fetch", url, "--delay-ms", "0", "--retries", "0"],
                         capture_output=True, text=True, timeout=8)
    if run.returncode == 2 and "CrawlError.Redirect" in run.stderr:
        assert not run.stdout
        return None
    assert run.returncode == 0, run
    return run.stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--spider", type=Path)
    args = parser.parse_args()
    clients = {"aiohttp": None}
    for name, path in vars(args).items():
        if path:
            clients[name] = path.resolve(strict=True)

    steps = [f"/step?n={i}" for i in range(6)]
    cases = [(["/loop"], True), (["/cycle", "/other-step"], True),
             (steps, False), (["/start-step", *steps[:-1]], False)]
    report = {}
    with server(KeepAlive) as site:
        for chain, cyclic in cases:
            path = chain[0]
            counts = report[path] = {}
            for name, binary in clients.items():
                site.clients.clear()
                result = spider(binary, site.url + path) if binary else asyncio.run(peer(site.url, path))
                assert result == ("<title>/step?n=5</title>" if chain == steps else None), (name, path, result)
                visits = [p for p, _, _ in site.clients]
                expected = chain * (6 // len(chain)) if cyclic and name != "spider" else chain
                assert visits == ["/robots.txt", *expected], (name, visits)
                counts[name] = len(visits) - 1
    print(json.dumps({"aiohttp": aiohttp.__version__, "page_requests": report}, indent=2))


if __name__ == "__main__":
    main()
