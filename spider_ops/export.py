"""Read a native JSONL export one record at a time and apply pipeline middleware."""

import asyncio
import sys
from contextlib import suppress

from pipeline.plan import decode, encode, normalize
from pipeline.worker import middleware, transform

MAX_LINE = 1024 * 1024


def record(line, previous):
    if len(line) > MAX_LINE + 1 or not line.endswith(b"\n"):
        raise ValueError("truncated or oversized export")
    page = decode(line)
    if (
        not isinstance(page, dict)
        or page.keys() != {"id", "url", "values", "status", "error", "redirect", "links"}
        or type(page["id"]) is not int
        or not previous < page["id"] < 2**53
        or not isinstance(page["url"], str)
        or not page["url"]
        or type(page["status"]) is not int
        or not 0 <= page["status"] <= 599
        or not isinstance(page["error"], str)
        or not isinstance(page["redirect"], str)
        or page["links"] != []
        or not isinstance(page["values"], list)
        or len(page["values"]) > 1000
        or not all(isinstance(value, str) for value in page["values"])
    ):
        raise ValueError("invalid export")
    target = page["redirect"]
    if target:
        if (
            page["status"] not in (301, 302, 303, 307, 308)
            or page["error"]
            or page["values"]
            or target == page["url"]
            or normalize(target)[0] != normalize(page["url"])[0]
        ):
            raise ValueError("invalid redirect record")
    elif page["error"]:
        if page["values"]:
            raise ValueError("failed page supplied values")
    elif not 200 <= page["status"] < 300 or page["status"] == 206:
        raise ValueError("invalid success status")
    return page


async def export(args):
    _, hooks = middleware(args.plugin, load=True)
    process = await asyncio.create_subprocess_exec(
        args.spider,
        "frontier",
        "export",
        args.directory,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        limit=MAX_LINE + 1,
    )
    previous = 0
    try:
        while line := await asyncio.wait_for(process.stdout.readline(), timeout=30):
            page = record(line, previous)
            previous = page["id"]
            row = {"ok": True, "source": page["url"], "key": str(previous), "data": page}
            item = await transform(row, [], hooks)
            if item is not None:
                encoded = encode(item["data"])
                if len(encoded) > MAX_LINE:
                    raise ValueError("oversized plugin result")
                sys.stdout.buffer.write(encoded + b"\n")
                sys.stdout.buffer.flush()
        if await asyncio.wait_for(process.wait(), timeout=5):
            raise ValueError("native export failed")
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.communicate()
