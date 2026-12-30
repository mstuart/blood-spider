"""Bounded, asynchronous native crawls with optional local Python middleware."""

import asyncio
from contextlib import suppress
from hashlib import sha256
import inspect
import json
import os
from pathlib import Path
import signal
import tempfile

from .plan import encode, MAX_BODY, MAX_ROWS


def middleware(paths, *, load=False):
    hooks = []
    signature = sha256()
    for path in paths:
        code = path.read_bytes()
        signature.update(sha256(code).digest())
        if load:
            module = {"__file__": str(path), "__name__": path.stem}
            exec(compile(code, str(path), "exec"), module)
            if not inspect.iscoroutinefunction(module.get("process")):
                raise ValueError("expected async def process(data, source, key) in middleware")
            hooks.append(module["process"])
    return signature.hexdigest(), hooks


async def transform(row, stages, hooks):
    if row["ok"] is not True or not row["key"]:
        raise ValueError("unverified row")
    data = row["data"]
    for stage in stages:
        field = stage["field"]
        value = data[field]
        op = stage["op"]
        if op == "keep":
            if type(value) is not type(stage["equals"]) or value != stage["equals"]:
                return None
        elif value is not None:
            data[field] = {"lower": str.lower, "strip": str.strip, "upper": str.upper}[op](value)
    for hook in hooks:
        data = await hook(data, row["source"], row["key"])
        if data is None:
            return None
        if not isinstance(data, dict):
            raise ValueError("expected a dictionary or None")
    return dict(key=row["key"], source=row["source"], data=data)


async def read_records(stream, stages, hooks):
    records = []
    total = filtered = size = 0
    async for line in stream:
        total += 1
        if total > MAX_ROWS:
            raise ValueError("too many rows")
        record = await transform(json.loads(line), stages, hooks)
        if record is None:
            filtered += 1
            continue
        size += len(encode(record)) + 1
        if size > MAX_BODY - 1024:
            raise ValueError("batch exceeds result limit")
        records.append(record)
    return {"records": records, "filtered": filtered}


async def crawl(binary, job, hooks):
    plan = job["plan"]
    seed = dict(plan["crawl"], url=job["url"], jobs=1)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "job.json")
        path.write_bytes(encode({"seeds": [seed], "schema": plan["schema"]}))
        env = os.environ.copy()
        env.pop("SPIDER_PIPELINE_TOKEN", None)
        process = await asyncio.create_subprocess_exec(
            binary, "run", path, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            limit=1024 * 1024, env=env, start_new_session=os.name == "posix")
        errors = asyncio.create_task(process.stderr.read())
        try:
            output = await read_records(process.stdout, plan["stages"], hooks)
            code = await process.wait()
            diagnostics = (await errors).decode(errors="replace").strip().splitlines()
            if code == 0:
                return output
            error = diagnostics[-1] if diagnostics else f"spider exited {code}"
            if code == 1 and error.startswith("{"):
                error = "no matches or rejected rows"
            retry = code < 0 or any(tag in error for tag in ("CrawlError.Transport", "CrawlError.Timeout"))
            return dict(error=error, retry=retry)
        finally:
            if process.returncode is None:
                with suppress(ProcessLookupError):
                    if os.name == "posix":
                        os.killpg(process.pid, signal.SIGKILL)
                    else:
                        process.kill()
                # Drain the pipe after cancellation, even if a malformed row filled it.
                while await process.stdout.read(65536):
                    pass
                await process.wait()
            await errors


async def worker(queue, binary, signature, hooks, timeout):
    async def call(action, payload):
        return await asyncio.to_thread(queue.call, action, payload)

    while True:
        job = await call("claim", {"hooks": signature})
        if "failed" in job:
            return bool(job["failed"])
        if "wait" in job:
            await asyncio.sleep(0.25)
            continue
        lease = dict(id=job["id"], token=job["token"])
        task = asyncio.create_task(asyncio.wait_for(crawl(binary, job, hooks), timeout))
        try:
            while not task.done():
                done, _ = await asyncio.wait([task], timeout=job["plan"]["lease_seconds"] / 3)
                if not done and not (await call("renew", lease))["accepted"]:
                    break
            else:
                try:
                    result = task.result()
                except TimeoutError:
                    result = dict(error="seed timeout", retry=True)
                except Exception as exc:
                    result = dict(error=f"native output or middleware failed ({type(exc).__name__})",
                                  retry=False)
                await call("fail" if "error" in result else "finish", lease | result)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def work(queue, args):
    binary = args.spider.resolve(strict=True)
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise ValueError("expected an executable spider binary")
    signature, hooks = middleware(args.middleware, load=True)
    results = await asyncio.gather(*(worker(queue, binary, signature, hooks, args.timeout)
                                     for _ in range(args.workers)))
    return int(any(results))
