"""A fixture-specific asynchronous crawler for the peer benchmark."""

import asyncio
import json
import os
import re
import ssl
import sys
from urllib.parse import urldefrag, urljoin
from urllib.robotparser import RobotFileParser

import aiohttp
from lxml import html

AGENT = "SpiderPeer/1.0"


async def crawl(origin, jobs):
    if not re.fullmatch(r"https?://127\.0\.0\.1:[0-9]+", origin) or not 1 <= jobs <= 16:
        raise ValueError("expected a loopback origin and 1–16 workers")
    tls = ssl.create_default_context(cafile=os.environ["SSL_CERT_FILE"]) if origin.startswith("https:") else True
    pool = aiohttp.TCPConnector(limit=jobs, limit_per_host=jobs, ssl=tls)
    async with aiohttp.ClientSession(connector=pool, headers={"User-Agent": AGENT},
                                     timeout=aiohttp.ClientTimeout(total=30)) as session:
        async def get(url):
            async with session.get(url, allow_redirects=False) as response:
                if response.status != 200:
                    raise RuntimeError(f"fixture returned {response.status}")
                return await response.read()

        seed = origin + "/"
        robots = RobotFileParser()
        robots.parse((await get(origin + "/robots.txt")).decode().splitlines())
        if not robots.can_fetch(AGENT, seed):
            raise ValueError("seed denied")

        async def extract(url):
            document = html.fromstring(await get(url))
            title, = document.iter("h1")
            value = title.text_content().strip()
            print(json.dumps({"source": url, "data": {"value": value}, "ok": bool(value)}), flush=True)
            return document

        root = await extract(seed)
        seen = {seed}
        children = []
        for href in root.xpath("//a/@href"):
            url, _ = urldefrag(urljoin(seed, href))
            if url.startswith(seed) and url not in seen and robots.can_fetch(AGENT, url):
                seen.add(url)
                children.append(url)

        # Claim one link per available worker, without waiting for the
        # preceding batch to finish. Stream rows in completion order.
        pending = iter(children)

        async def worker():
            for url in pending:
                await extract(url)

        async with asyncio.TaskGroup() as group:
            for _ in range(jobs):
                group.create_task(worker())


if __name__ == "__main__":
    asyncio.run(crawl(sys.argv[1], int(sys.argv[2])))
