"""Ordered aiohttp/lxml peer for this one-level, same-origin status fixture."""

import asyncio
from collections import deque
import json
import os
from pathlib import Path
import re
import ssl
import sys
from urllib.parse import urldefrag, urljoin
from urllib.robotparser import RobotFileParser

import aiohttp
from lxml import html

AGENT = "SpiderPeer/1.0"


async def crawl(origin, jobs, stats):
    if not re.fullmatch(r"https?://127\.0\.0\.1:[0-9]+", origin) or not 1 <= jobs <= 16:
        raise ValueError("expected a loopback origin and 1–16 jobs")
    tls = ssl.create_default_context(cafile=os.environ["SSL_CERT_FILE"]) if origin.startswith("https:") else True
    pool = aiohttp.TCPConnector(limit=jobs, limit_per_host=jobs, ssl=tls)
    failures = []
    async with aiohttp.ClientSession(connector=pool, headers={"User-Agent": AGENT},
                                     timeout=aiohttp.ClientTimeout(total=30)) as session:
        async def get(url):
            async with session.get(url, allow_redirects=False) as response:
                return response.status, await response.read()

        seed = origin + "/"
        robots = RobotFileParser()
        status, rules = await get(origin + "/robots.txt")
        robots.parse(rules.decode().splitlines())
        if status != 200 or not robots.can_fetch(AGENT, seed):
            raise ValueError("robots failed or seed denied")

        def emit(url, doc):
            heading, = doc.iter("h1")
            value = heading.text_content().strip()
            print(json.dumps(dict(source=url, ok=bool(value), data=dict(value=value)),
                             separators=(",", ":")), flush=True)

        status, body = await get(seed)
        if status != 200:
            raise ValueError("seed failed")
        root = html.fromstring(body)
        emit(seed, root)
        seen, children = {seed}, []
        for href in root.xpath("//a/@href"):
            url, _ = urldefrag(urljoin(seed, href))
            if url.startswith(seed) and url not in seen and robots.can_fetch(AGENT, url):
                seen.add(url)
                children.append(url)

        # Let the connector refill while an earlier response blocks ordered output.
        todo = iter(enumerate(children, 1))
        pending = deque()
        async with asyncio.TaskGroup() as group:
            while True:
                while len(pending) < 64 and (item := next(todo, None)):
                    index, url = item
                    pending.append((index, url, group.create_task(get(url))))
                if not pending:
                    break
                index, url, task = pending.popleft()
                status, body = await task
                if status == 200:
                    emit(url, html.fromstring(body))
                else:
                    failures.append(dict(index=index, depth=1, kind="http", status=status))

    attempts = len(children) + 1
    stats.write_text(json.dumps(dict(attempted=attempts, succeeded=attempts - len(failures),
                                     skipped=0, failed=len(failures), pending=0, failures=failures),
                                separators=(",", ":")) + "\n")
    if failures:
        print(f"peer: {len(failures)} child requests failed out of {attempts} attempts", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(crawl(sys.argv[1], int(sys.argv[2]), Path(sys.argv[3]))))
