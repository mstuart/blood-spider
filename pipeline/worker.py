"""Bounded, asynchronous native crawls with optional local Python middleware."""

import asyncio
from contextlib import suppress
from hashlib import sha256
from http.client import IncompleteRead
import inspect
import math
import os
from pathlib import Path
import re
import signal
import sys
import tempfile

from .plan import decode, encode, integer, normalize, validate_settings, MAX_BODY, MAX_ROWS, PrecisionError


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


class MiddlewareError(Exception):
    """A hook failed independently of the native worker's transport."""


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
        try:
            data = await hook(data, row["source"], row["key"])
        except Exception:
            # Hook timeouts and pipe errors must not trigger a seed retry.
            raise MiddlewareError from None
        if data is None:
            return None
        if not isinstance(data, dict):
            raise ValueError("expected a dictionary or None")
    return dict(key=row["key"], source=row["source"], data=data)


class ProtocolError(Exception):
    """A native process stopped or produced a batch we cannot trust."""


def failure(error, *, killed=False):
    retry = killed or any(tag in error for tag in ("CrawlError.Transport", "CrawlError.Timeout"))
    return dict(error=error, retry=retry)


def check_summary(frame, total, limit):
    stats = frame["summary"]
    error = frame["error"]
    if (frame.keys() != {"id", "summary", "error"} or not isinstance(error, str)
            or not isinstance(stats, dict)
            or stats.keys() != {"seeds", "pages", "emitted", "rejected", "filtered", "duplicates"}
            or any(type(n) is not int or n < 0 for n in stats.values())
            or stats["emitted"] != total or stats["filtered"] or stats["duplicates"]
            or stats["pages"] > limit or stats["seeds"] > 1
            or (not error and (stats["seeds"] != 1 or not stats["pages"] or not total
                               or stats["rejected"]))):
        raise ProtocolError("invalid worker summary")
    return error


def valid_observation(row, check, field, key):
    name = field["name"]
    if not isinstance(check, dict) or check["name"] != name:
        return False
    raw = check["value"]
    value = row["data"][name]
    if check["status"] == "absent":
        return (name != key and field.get("required") is False
                and raw == "" and value is None)
    if check["status"] != "ok" or not isinstance(raw, str) or not raw:
        return False
    # Match the native field value before JSON numeric conversion.
    if name == key and raw != row["key"]:
        return False
    kind = field.get("type", "text")
    if kind == "boolean":
        return type(value) is bool and raw == ("true" if value else "false")
    if kind == "integer":
        return (type(value) is int and -(2**63) <= value < 2**63
                and re.fullmatch(r"-?(?:0|[1-9][0-9]*)", raw) and int(raw) == value)
    if kind == "number":
        # The native writer preserves the spelling of a numeric observation.
        # Python compares 29 and 29.0 as equal, but the queue distinguishes them.
        return (type(value) is (float if "." in raw else int) and math.isfinite(value)
                and re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", raw)
                and decode(raw) == value)
    if kind == "absolute_url":
        return value == raw and normalize(raw)[1] == raw
    return kind in ("text", "url") and value == raw


async def read_frame(stream, request_id, total, job):
    try:
        line = await stream.readline()
        # A one-shot process closes stdout and supplies its summary on stderr.
        # A partial final line in either mode is an interrupted attempt.
        if request_id is None and not line:
            return None, ""
        if not line.endswith(b"\n") or len(line) > 1048576:
            raise ProtocolError("missing or oversized worker frame")
        frame = decode(line)
        if request_id is None:
            row = frame
        else:
            if not isinstance(frame, dict) or type(frame["id"]) is not int or frame["id"] != request_id:
                raise ProtocolError("wrong worker request id")
            if "summary" in frame:
                return None, check_summary(frame, total, job["plan"]["crawl"].get("limit", 50))
            if frame.keys() != {"id", "row"}:
                raise ProtocolError("invalid worker frame")
            row = frame["row"]
        schema = job["plan"]["schema"]
        fields = schema["fields"]
        if (not isinstance(row, dict)
                or row.keys() != {"source", "key", "ok", "data", "checks"} or row["ok"] is not True
                or not isinstance(row["key"], str) or not row["key"]
                or normalize(row["source"])[0] != normalize(job["url"])[0]
                or not isinstance(row["data"], dict)
                or row["data"].keys() != {field["name"] for field in fields}
                or not isinstance(row["checks"], list) or len(row["checks"]) != len(fields)
                or any(not valid_observation(row, c, f, schema["key"])
                       for c, f in zip(row["checks"], fields))):
            raise ProtocolError("invalid worker row")
        return row, None
    except PrecisionError:
        raise  # A retry cannot restore decimal precision.
    except (TypeError, ValueError, KeyError, RecursionError, OverflowError) as exc:
        raise ProtocolError("malformed worker output") from exc


async def read_records(stream, job, hooks, request_id=None):
    records = []
    total = filtered = size = 0
    while True:
        row, error = await read_frame(stream, request_id, total, job)
        if error is not None:
            if error:
                return failure(error)
            break
        total += 1
        if total > MAX_ROWS:
            raise ValueError("too many rows")
        record = await transform(row, job["plan"]["stages"], hooks)
        if record is None:
            filtered += 1
            continue
        wire = encode(record)
        size += len(wire) + 1
        if size > MAX_BODY - 1024:
            raise ValueError("batch exceeds result limit")
        # Freeze middleware output with the same JSON types as a remote finish.
        records.append(decode(wire))
    return {"records": records, "filtered": filtered}


async def finish_cleanup(future):
    # A timeout, lease loss and supervisor shutdown can overlap. Keep the
    # reap operation alive and join it before propagating cancellation.
    cancelled = False
    while not future.done():
        try:
            await asyncio.shield(future)
        except asyncio.CancelledError:
            cancelled = True
    result = future.result()
    if cancelled:
        raise asyncio.CancelledError
    return result


async def spawn(binary, *command, persistent=False):
    env = os.environ.copy()
    env.pop("SPIDER_PIPELINE_TOKEN", None)
    creating = asyncio.create_task(asyncio.create_subprocess_exec(
        binary, *command, stdout=asyncio.subprocess.PIPE,
        stdin=asyncio.subprocess.PIPE if persistent else asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL if persistent else asyncio.subprocess.PIPE,
        limit=1024 * 1024, env=env, start_new_session=os.name == "posix"))
    try:
        return await asyncio.shield(creating)
    except asyncio.CancelledError:
        # The OS may already have started a child, but the pipe transports
        # are not connected yet. Wait for its handle before stopping it.
        async def discard():
            process = await creating
            await stop(process)

        await finish_cleanup(asyncio.create_task(discard()))
        raise


async def stop(process, errors=None):
    if process.returncode is None:
        with suppress(ProcessLookupError):
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
    # An interrupted spawn may not yet have a one-shot stderr reader.
    if process.stderr is not None and errors is None:
        errors = asyncio.create_task(process.stderr.read())

    async def reap():
        # Drain the pipe even if a malformed row filled it.
        while await process.stdout.read(65536):
            pass
        await process.wait()
        if errors is not None:
            await errors

    await finish_cleanup(asyncio.create_task(reap()))


async def crawl(binary, job, hooks):
    plan = job["plan"]
    seed = dict(plan["crawl"], url=job["url"], jobs=1)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "job.json")
        path.write_bytes(encode({"seeds": [seed], "schema": plan["schema"]}))
        process = await spawn(binary, "run", path)
        errors = asyncio.create_task(process.stderr.read())
        try:
            output = await read_records(process.stdout, job, hooks)
            code = await process.wait()
            diagnostics = (await errors).decode(errors="replace").strip().splitlines()
            if code == 0:
                if not diagnostics:
                    raise ProtocolError("missing job summary")
                total = len(output["records"]) + output["filtered"]
                try:
                    summary = decode(diagnostics[-1])
                except (ValueError, RecursionError) as exc:
                    raise ProtocolError("malformed job summary") from exc
                check_summary(dict(id=0, summary=summary, error=""),
                              total, plan["crawl"].get("limit", 50))
                return output
            error = diagnostics[-1] if diagnostics else f"spider exited {code}"
            if code == 1 and error.startswith("{"):
                error = "no matches or rejected rows"
            return failure(error, killed=code < 0)
        finally:
            await stop(process, errors)


class Slot:
    def __init__(self, binary, persistent, hooks):
        self.binary = binary
        self.persistent = persistent
        self.hooks = hooks
        self.process = None
        self.request_id = 0

    async def reset(self):
        if self.process is not None:
            await stop(self.process)
            self.process = None

    async def close(self):
        if self.process is not None:
            self.process.stdin.close()
            try:
                with suppress(TimeoutError):
                    await asyncio.wait_for(self.process.wait(), 1)
            finally:
                await self.reset()

    async def run(self, job):
        if not self.persistent:
            return await crawl(self.binary, job, self.hooks)
        self.request_id += 1
        plan = job["plan"]
        seed = dict(plan["crawl"], url=job["url"], schema=plan["schema"])
        request = encode(dict(id=self.request_id, seed=seed))
        if len(request) > 131072:
            raise ValueError("worker request exceeds 128 KiB")
        if self.process is not None and self.process.returncode is not None:
            await self.reset()
        if self.process is None:
            self.process = await spawn(self.binary, "worker", persistent=True)
        self.process.stdin.write(request + b"\n")
        await self.process.stdin.drain()
        return await read_records(self.process.stdout, job, self.hooks, self.request_id)


async def run_timed(slot, job, timeout):
    # A renewal may still be awaiting the coordinator at the deadline. Stop
    # the child here so it cannot keep crawling until that call returns.
    completed = False
    try:
        async with asyncio.timeout(timeout):
            result = await slot.run(job)
        completed = True
        return result
    except TimeoutError:
        return dict(error="seed timeout", retry=True)
    except MiddlewareError:
        return dict(error="middleware failed", retry=False)
    except PrecisionError as exc:
        return dict(error=str(exc), retry=False)
    except (ProtocolError, BrokenPipeError, ConnectionResetError):
        return dict(error="worker exited or sent an invalid response", retry=True)
    except Exception as exc:
        return dict(error=f"native output or middleware failed ({type(exc).__name__})", retry=False)
    finally:
        if not completed:
            await slot.reset()


async def attempt(call, slot, job, timeout, *, claimed_at=None):
    loop = asyncio.get_running_loop()
    started = loop.time() if claimed_at is None else claimed_at
    seconds = job["plan"]["lease_seconds"]
    # Dispatch precedes the coordinator's lease update. Count the round trip
    # against the lease and leave a little time to kill and reap the child.
    budget = seconds - 0.25
    if loop.time() >= started + budget:
        await slot.reset()
        return
    lease = dict(id=job["id"], token=job["token"])
    task = asyncio.create_task(run_timed(slot, job, timeout))
    accepted = False
    try:
        while not task.done():
            delay = started + seconds / 3 - loop.time()
            done, _ = await asyncio.wait([task], timeout=max(0, delay))
            if done:
                break
            deadline = started + budget
            sent = loop.time()
            if sent >= deadline:
                return
            renewal = asyncio.timeout_at(deadline)
            try:
                async with renewal:
                    try:
                        response = await call("renew", lease)
                    except (OSError, IncompleteRead):
                        # Only an active token can renew. Retry here, outside
                        # the blocking call that may outlive cancellation,
                        # keeping the original deadline and dispatch time.
                        if loop.time() >= deadline:
                            return
                        response = await call("renew", lease)
            except TimeoutError:
                if not renewal.expired():
                    raise
                return
            # An overdue reply may race the event loop's timeout callback.
            if loop.time() >= deadline or not response["accepted"]:
                return
            started = sent
        if loop.time() >= started + budget:
            return
        result = task.result()
        response = await call("fail" if "error" in result else "finish", lease | result)
        accepted = response["accepted"]
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if not accepted:
            await slot.reset()


async def worker(queue, slot, signature, args):
    async def call(action, payload):
        response = await asyncio.to_thread(queue.call, action, payload)
        if action != "claim" and type(response.get("accepted")) is not bool:
            raise ValueError("invalid coordinator response")
        return response

    idle = None
    pause = 0.05
    loop = asyncio.get_running_loop()
    try:
        while True:
            claimed_at = loop.time()
            job = await call("claim", {"hooks": signature})
            if job.keys() in ({"failed"}, {"failed", "conflicts"}):
                integer(job["failed"], 0, 100000)
                conflicts = integer(job.get("conflicts", 0), 0, 100000 * MAX_ROWS)
                if idle is None:
                    idle = loop.time() + args.idle_timeout
                if loop.time() >= idle:
                    return job["failed"], conflicts
                await asyncio.sleep(min(0.5, idle - loop.time()))
                continue
            idle = None
            if job.keys() == {"wait"} and job["wait"] is True:
                await asyncio.sleep(pause)
                pause = min(1.0, pause * 2)
                continue
            pause = 0.05
            # A remote claim is data only. Apply the same allowlist as at init,
            # including when falling back to a single-use native process.
            if job.keys() != {"id", "url", "token", "plan"}:
                raise ValueError("invalid lease")
            validate_settings(job["plan"])
            normalize(job["url"])
            integer(job["id"], 1, 2**63 - 1)
            if not isinstance(job["token"], str) or len(job["token"]) != 48:
                raise ValueError("invalid lease token")
            await attempt(call, slot, job, args.timeout, claimed_at=claimed_at)
    finally:
        await slot.close()


async def work(queue, args):
    binary = args.spider.resolve(strict=True)
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise ValueError("expected an executable spider binary")
    signature, hooks = middleware(args.middleware, load=True)
    slots = [asyncio.create_task(worker(queue, Slot(binary, args.persistent, hooks), signature, args))
             for _ in range(args.workers)]
    try:
        results = await asyncio.gather(*slots)
    except BaseException:
        # A single slot can fail while its peers are still starting or
        # stopping children. Join them before asyncio.run closes the loop.
        for task in slots:
            if not task.done() and not task.cancelling():
                task.cancel()
        await finish_cleanup(asyncio.gather(*slots, return_exceptions=True))
        raise
    conflicts = max(count for _, count in results)
    if conflicts:
        print(f"pipeline: {conflicts} {'key has' if conflicts == 1 else 'keys have'} conflicting values. "
              "Run python3 -m pipeline conflicts DATABASE.", file=sys.stderr)
    return int(any(failed or count for failed, count in results))
