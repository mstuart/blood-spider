"""Extract from HTML strings with the local Blood Spider CLI."""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import threading
import time
import weakref
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import partial
from typing import Generic, Literal, TypedDict, TypeVar

__all__ = [
    "ArchivePage", "ArchiveSession", "Article", "Collection", "ExtractionSession",
    "JsonLdIssue", "JsonLdItem", "JsonLdReport", "JsonLdSession", "MarkdownSession",
    "Page", "Row", "Spider", "SpiderError",
]
T = TypeVar("T")


class ArchivePage(TypedDict):
    """Saved markup and the URL it came from. Neither field is fetched."""

    url: str
    html: str


@dataclass(frozen=True)
class Row:
    """Only accepted or recovered fields carry values. Inspect status for the rest."""

    key: str
    ok: bool
    data: dict[str, str | int | float | bool | None]
    status: dict[str, str]


def _rows(value: object, *, recovery: bool) -> list[Row]:
    if not isinstance(value, list) or not value:
        raise ValueError("expected extraction rows")
    rows = []
    keys = set()
    for row in value:
        if not isinstance(row, dict) or not _string(row["key"]) or type(row["ok"]) is not bool:
            raise ValueError("invalid row")
        data, status = row["data"], row["status"]
        if not isinstance(data, dict) or not isinstance(status, dict) or not status or data.keys() != status.keys():
            raise ValueError("mismatched fields")
        if row["key"] in keys or (rows and data.keys() != rows[0].data.keys()):
            raise ValueError("inconsistent record identity")
        keys.add(row["key"])
        ok = True
        for name, state in status.items():
            item = data[name]
            if not name or not _string(state):
                raise ValueError("missing field or status")
            if state == "recovered" and not recovery:
                raise ValueError("unexpected recovery without a threshold")
            if state in ("ok", "recovered"):
                if type(item) not in (str, int, bool, float) or (isinstance(item, float) and not math.isfinite(item)):
                    raise ValueError("expected a scalar")
            elif item is not None:
                raise ValueError("unverified value")
            elif state != "absent":
                ok = False
        if ok != row["ok"]:
            raise ValueError("inconsistent row status")
        rows.append(Row(row["key"], ok, data, status))
    return rows


class SpiderError(RuntimeError):
    """Spider could not run, returned a bad reply or rejected a single page."""


@dataclass(frozen=True)
class Article:
    title: str
    author: str
    published: str
    canonical: str
    text: str
    blocks: int


@dataclass(frozen=True)
class Collection:
    """The selected region and its text blocks in document order."""

    text: str
    blocks: int
    region: Literal["main", "document"]


@dataclass(frozen=True)
class Page(Generic[T]):
    """An empty article, collection or Markdown body has ok=False and retains its value."""

    ok: bool
    value: T | None = None
    error: str | None = None

    def unwrap(self) -> T:
        if self.value is None:
            raise SpiderError(f"Spider rejected the page ({self.error})")
        return self.value


def _string(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("expected a string")
    return value


def _strings(value: object) -> list[str]:
    if not isinstance(value, list):
        raise TypeError("expected a list")
    return [_string(item) for item in value]


def _article(value: object) -> Article:
    if (
        not isinstance(value, dict)
        or type(value.get("blocks")) is not int
        or value["blocks"] < 0
    ):
        raise TypeError("invalid article")
    return Article(
        title=_string(value["title"]),
        author=_string(value["author"]),
        published=_string(value["published"]),
        canonical=_string(value["canonical"]),
        text=_string(value["text"]),
        blocks=value["blocks"],
    )


def _collection(value: object) -> Collection:
    if (
        not isinstance(value, dict)
        or value.get("region") not in ("main", "document")
        or type(value.get("blocks")) is not int
        or not 0 <= value["blocks"] <= 20_000
    ):
        raise TypeError("invalid collection")
    text = _string(value.get("text"))
    count = value["blocks"]
    # Bound the split even if a malformed reply contains millions of separators.
    parts = text.split("\n\n", count) if text else []
    if (
        len(parts) != count
        or (not text and value["region"] != "document")
        or any(not part.strip(" \t") or "\n" in part or "\r" in part for part in parts)
    ):
        raise TypeError("invalid collection blocks")
    return Collection(text=text, blocks=count, region=value["region"])


@dataclass(frozen=True)
class JsonLdItem:
    script: int
    pointer: str
    value: dict[str, object]


@dataclass(frozen=True)
class JsonLdIssue:
    script: int
    reason: str


@dataclass(frozen=True)
class JsonLdReport:
    """Matches and rejected scripts from one page, both in script order."""

    scripts: int
    items: list[JsonLdItem]
    issues: list[JsonLdIssue]


def _jsonld_options(type_name: str | None) -> tuple[str, ...]:
    if type_name is None:
        return ()
    name = _string(type_name)
    if (not name or name != name.strip() or name.startswith("--")
            or "\0" in name or len(name.encode("utf-8")) > 8192):
        raise ValueError("invalid JSON-LD type")
    return ("--type", name)


def _jsonld(value: object) -> JsonLdReport:
    if not isinstance(value, dict) or value.keys() != {"scripts", "items", "issues"}:
        raise ValueError("invalid JSON-LD report")
    count = value["scripts"]
    if (
        type(count) is not int or not 0 <= count <= 256
        or not isinstance(value["items"], list) or len(value["items"]) > 10_000
        or not isinstance(value["issues"], list) or len(value["issues"]) > count
    ):
        raise ValueError("invalid JSON-LD counts")
    issues = []
    rejected = set()
    previous = 0
    for issue in value["issues"]:
        if not isinstance(issue, dict) or issue.keys() != {"script", "reason"}:
            raise ValueError("invalid JSON-LD issue")
        script = issue["script"]
        if type(script) is not int or not previous < script <= count or issue["reason"] not in (
            "empty", "external", "invalid_json", "duplicate_key", "invalid_node", "invalid_type"
        ):
            raise ValueError("invalid JSON-LD issue")
        previous = script
        rejected.add(script)
        issues.append(JsonLdIssue(script, issue["reason"]))
    items = []
    seen = set()
    previous = 0
    for item in value["items"]:
        if not isinstance(item, dict) or item.keys() != {"script", "pointer", "value"}:
            raise ValueError("invalid JSON-LD item")
        script = item["script"]
        pointer = _string(item["pointer"])
        if (
            type(script) is not int or not 1 <= script <= count or script < previous
            or script in rejected or not isinstance(item["value"], dict)
            or len(pointer.encode("utf-8")) > 4096 or (pointer and not pointer.startswith("/"))
            or re.search(r"~(?![01])", pointer) or (script, pointer) in seen
        ):
            raise ValueError("invalid JSON-LD match")
        seen.add((script, pointer))
        previous = script
        items.append(JsonLdItem(script, pointer, item["value"]))
    return JsonLdReport(count, items, issues)


def _invalid_number(token: str):
    raise ValueError("non-finite JSON number")


def _unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON member")
    return fields


def _decode(raw: bytes | bytearray, key: str, parse: Callable[[object], T]) -> Page[T]:
    if key == "jsonld":
        row = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_unique,
            parse_float=Decimal, parse_constant=_invalid_number,
        )
    else:
        row = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    if not isinstance(row, dict) or type(row.get("ok")) is not bool:
        raise ValueError("invalid status")
    ok = row["ok"]
    if key == "jsonld" and len(row) != 2:
        raise ValueError("invalid JSON-LD envelope")
    if "error" in row:
        if ok or key in row or not _string(row["error"]):
            raise ValueError("invalid error")
        return Page(False, error=row["error"])
    value = parse(row[key])
    if key == "rows":
        expected = all(item.ok for item in value)
    elif isinstance(value, JsonLdReport):
        expected = bool(value.items) and not value.issues
    elif key in ("values", "links"):
        expected = True
    else:
        expected = bool(value.text if isinstance(value, (Article, Collection)) else value)
    if ok != expected:
        raise ValueError("inconsistent status")
    return Page(ok, value)


_MAX_OUTPUT = 64 * 1024**2


def _execute(args: list[str], data: bytearray, timeout: float) -> subprocess.CompletedProcess:
    """Bound the whole exchange, including EOF after the process exits."""
    pipes = _Pipes(args, timeout, batch=data)
    try:
        code = pipes.finish(time.monotonic() + timeout)
        return subprocess.CompletedProcess(args, code, pipes.output, pipes.stderr)
    except BaseException:
        pipes.abort()
        raise


def _frames(pages: Iterable[str | ArchivePage], *, archive: bool = False) -> tuple[bytearray, int]:
    if isinstance(pages, str):
        raise TypeError("pass an iterable of pages to a batch method")
    data = bytearray()
    count = 0
    item: str | dict[str, str]
    for count, page in enumerate(pages, 1):
        if archive:
            if not isinstance(page, dict) or page.keys() != {"url", "html"}:
                raise TypeError("expected an archive page with url and html")
            item = {"url": _string(page["url"]), "html": _string(page["html"])}
        else:
            item = _string(page)
        frame = json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(frame) > 4 * 1024**2:
            raise ValueError(f"encoded page {count} exceeds 4 MiB")
        data.extend(frame)
        data.append(10)
        if count > 1000 or len(data) > 16 * 1024**2:
            raise ValueError("split batches larger than 1000 pages or 16 MiB")
    return data, count


def _flag(name: str, enabled: bool) -> tuple[str, ...]:
    if type(enabled) is not bool:
        raise TypeError(f"{name} must be a boolean")
    return ("--" + name.replace("_", "-"),) if enabled else ()


def _extract_options(
    schema: str | os.PathLike[str] | None,
    baseline: str | os.PathLike[str] | None,
    memory: str | os.PathLike[str] | None,
    recover_at: int | None,
) -> tuple[str, ...]:
    sources = [
        (flag, path)
        for flag, path in (("--schema", schema), ("--baseline", baseline), ("--memory", memory))
        if path is not None
    ]
    if len(sources) != 1:
        raise ValueError("provide exactly one schema, baseline or memory path")
    flag, source = sources[0]
    path = _string(os.fspath(source))
    if not path or "\0" in path:
        raise ValueError("invalid path")
    options: tuple[str, ...] = (flag, path)
    if recover_at is not None:
        if flag == "--schema" or type(recover_at) is not int or not 75 <= recover_at <= 100:
            raise ValueError("recovery requires a baseline or memory and an integer from 75 to 100")
        options += ("--recover-at", str(recover_at))
    return options


def _check_exit(code: int, stderr: bytes | bytearray, mode: str) -> None:
    if code not in (0, 1):
        detail = stderr[:512].decode("utf-8", "replace").strip()
        raise SpiderError(
            f"Spider batch {mode} exited with {code} {detail}".rstrip()
        )


def _replies(
    output: bytes | bytearray, count: int, mode: str, key: str, parse: Callable[[object], T]
) -> list[Page[T]]:
    # One extra separator is enough to reject a reply flood.
    lines = output.split(b"\n", count + 1)
    if len(lines) != count + 1 or lines[-1]:
        raise SpiderError(f"expected {count} newline-terminated replies")
    results: list[Page[T]] = []
    for index, raw in enumerate(lines[:-1], 1):
        try:
            results.append(_decode(raw, key, parse))
        except (KeyError, ValueError, TypeError, RecursionError, InvalidOperation) as error:
            raise SpiderError(f"invalid {mode} reply for page {index}") from error
    return results


class Spider:
    """One subprocess per call or explicit session. The timeout is in seconds."""

    def __init__(
        self, binary: str | os.PathLike[str] | None = None, *, timeout: float = 30
    ):
        self.binary = (
            os.fspath(binary)
            if binary is not None
            else os.getenv("SPIDER_BIN", "spider")
        )
        if not self.binary or "\0" in self.binary:
            raise ValueError("invalid Spider executable")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be positive and finite")
        self.timeout = timeout

    def _batch(
        self,
        mode: str,
        arg: str | None,
        pages: Iterable[str | ArchivePage],
        key: str,
        parse: Callable[[object], T],
        options: tuple[str, ...] = (),
        *,
        archive: bool = False,
    ) -> list[Page[T]]:
        args = [self.binary, "batch", mode]
        if mode in ("css", "xpath", "links") and not archive:
            arg = _string(arg)
            if not arg.strip() or "\0" in arg:
                raise ValueError("expected a nonempty selector or URL without NUL")
            if options and arg.startswith("--"):
                raise ValueError("a repair selector cannot start with --")
            args.append(arg)
        args.extend(options)
        data, count = _frames(pages, archive=archive)
        try:
            proc = _execute(args, data, self.timeout)
        except subprocess.TimeoutExpired as error:
            raise SpiderError(
                f"Spider {mode} timed out after {self.timeout}s"
            ) from error
        except OSError as error:
            raise SpiderError(f"cannot run Spider ({error})") from error
        _check_exit(proc.returncode, proc.stderr, mode)
        results = _replies(proc.stdout, count, mode, key, parse)
        if bool(proc.returncode) != any(not row.ok for row in results):
            raise SpiderError("Spider exit status disagrees with its replies")
        return results

    def extract_session(
        self,
        *,
        schema: str | os.PathLike[str] | None = None,
        baseline: str | os.PathLike[str] | None = None,
        memory: str | os.PathLike[str] | None = None,
        recover_at: int | None = None,
    ) -> ExtractionSession:
        """Open a worker with one fixed rule. Use as a context manager or call close()."""
        return ExtractionSession(
            self, schema=schema, baseline=baseline, memory=memory, recover_at=recover_at
        )

    def extract_many(
        self,
        pages: Iterable[str],
        *,
        schema: str | os.PathLike[str] | None = None,
        baseline: str | os.PathLike[str] | None = None,
        memory: str | os.PathLike[str] | None = None,
        recover_at: int | None = None,
    ) -> list[Page[list[Row]]]:
        """Check pages against a local schema, baseline or approved memory file."""
        options = _extract_options(schema, baseline, memory, recover_at)
        parse = partial(_rows, recovery=recover_at is not None)
        return self._batch("extract", None, pages, "rows", parse, options)

    def extract(
        self,
        html: str,
        *,
        schema: str | os.PathLike[str] | None = None,
        baseline: str | os.PathLike[str] | None = None,
        memory: str | os.PathLike[str] | None = None,
        recover_at: int | None = None,
    ) -> list[Row]:
        """Return checked rows, including rows with fields that need review."""
        return self.extract_many(
            [html], schema=schema, baseline=baseline, memory=memory, recover_at=recover_at
        )[0].unwrap()

    def css_many(
        self, pages: Iterable[str], selector: str, *, repair_html: bool = False
    ) -> list[Page[list[str]]]:
        options = _flag("repair_html", repair_html)
        return self._batch("css", selector, pages, "values", _strings, options)

    def xpath_many(
        self, pages: Iterable[str], expression: str, *, repair_html: bool = False
    ) -> list[Page[list[str]]]:
        options = _flag("repair_html", repair_html)
        return self._batch("xpath", expression, pages, "values", _strings, options)

    def links_many(self, pages: Iterable[str], base_url: str) -> list[Page[list[str]]]:
        return self._batch("links", base_url, pages, "links", _strings)

    def archive_session(self) -> ArchiveSession:
        """Reuse one offline links worker across batches of saved pages."""
        return ArchiveSession(self)

    def archive_links(self, pages: Iterable[ArchivePage]) -> list[Page[list[str]]]:
        """Resolve same-origin links against each saved page's own URL in one batch."""
        return self._batch("links", None, pages, "links", _strings, archive=True)

    def jsonld_session(self, *, type_name: str | None = None) -> JsonLdSession:
        """Reuse one offline worker with a fixed optional JSON-LD type filter."""
        return JsonLdSession(self, type_name=type_name)

    def jsonld_many(
        self, pages: Iterable[str], *, type_name: str | None = None
    ) -> list[Page[JsonLdReport]]:
        """Keep complete, partial and empty JSON-LD reports in page order."""
        options = _jsonld_options(type_name)
        return self._batch("jsonld", None, pages, "jsonld", _jsonld, options)

    def jsonld(self, html: str, *, type_name: str | None = None) -> JsonLdReport:
        """Read inline JSON-LD. Inspect issues before importing partial results."""
        return self.jsonld_many([html], type_name=type_name)[0].unwrap()

    def article_many(self, pages: Iterable[str]) -> list[Page[Article]]:
        return self._batch("article", None, pages, "article", _article)

    def collection_many(
        self, pages: Iterable[str], *, filter_controls: bool = False
    ) -> list[Page[Collection]]:
        options = _flag("filter_controls", filter_controls)
        return self._batch("collection", None, pages, "collection", _collection, options)

    def markdown_session(self, *, main: bool = False) -> MarkdownSession:
        """Reuse one offline worker with a fixed Markdown mode across batches."""
        return MarkdownSession(self, main=main)

    def markdown_many(self, pages: Iterable[str], *, main: bool = False) -> list[Page[str]]:
        return self._batch("markdown", None, pages, "markdown", _string, _flag("main", main))

    def css(self, html: str, selector: str, *, repair_html: bool = False) -> list[str]:
        """Select from saved HTML. Repair can change which duplicate attribute wins.

        >>> html = "<li data-id=A data-id=B>Oak"
        >>> Spider().css(html, "li::attr(data-id)", repair_html=True)
        ['A']
        """
        return self.css_many([html], selector, repair_html=repair_html)[0].unwrap()

    def xpath(self, html: str, expression: str, *, repair_html: bool = False) -> list[str]:
        return self.xpath_many([html], expression, repair_html=repair_html)[0].unwrap()

    def links(self, html: str, base_url: str) -> list[str]:
        return self.links_many([html], base_url)[0].unwrap()

    def article(self, html: str) -> Article:
        return self.article_many([html])[0].unwrap()

    def collection(self, html: str, *, filter_controls: bool = False) -> Collection:
        return self.collection_many([html], filter_controls=filter_controls)[0].unwrap()

    def markdown(self, html: str, *, main: bool = False) -> str:
        """Use main=True to omit likely navigation and other surrounding content.

        >>> Spider().markdown("<nav>Home</nav>", main=True)
        ''
        """
        return self.markdown_many([html], main=main)[0].unwrap()


_workers: weakref.WeakSet[_Pipes] = weakref.WeakSet()


def _after_fork() -> None:
    # The child has descriptors but no pump threads. Even an idle copy of
    # stdin prevents the parent from delivering EOF to its worker.
    for worker in _workers:
        worker.inherited = True
        worker.close_streams()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_after_fork)


class _Pipes:
    """Each thread owns one unbuffered pipe. No pipe I/O holds the condition."""

    def __init__(self, args: list[str], timeout: float, *, batch: bytearray | None = None):
        self.mode = args[2]
        self.single_use = batch is not None
        self.timeout = timeout
        self.changed = threading.Condition()
        self.closing = self.eof = False
        self.fault: str | None = None
        self.request = batch
        self.remaining = 0
        self.output = bytearray()
        self.stderr = bytearray()
        self.threads: list[threading.Thread] = []
        self.inherited = False
        self.proc = subprocess.Popen(
            args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0
        )
        try:
            _workers.add(self)
            for task in (self._send, self._receive, self._errors):
                thread = threading.Thread(target=self._run, args=(task,), daemon=True)
                thread.start()
                self.threads.append(thread)
        except BaseException:
            self.abort()
            raise

    def _run(self, task: Callable[[], None]) -> None:
        try:
            task()
        except BrokenPipeError:
            # A rejected rule may close stdin before reading any input.
            with self.changed:
                self.eof = True
                self.changed.notify_all()
        except BaseException as exc:
            with self.changed:
                if self.fault is None:
                    self.fault = f"Spider {self.mode} pipe failure ({exc})"
                self.changed.notify_all()
            self._stop()
            self.proc.kill()
            self.proc.wait()

    def _send(self) -> None:
        assert self.proc.stdin is not None
        with self.proc.stdin as stream:
            while True:
                with self.changed:
                    self.changed.wait_for(lambda: self.closing or self.request is not None)
                    if self.closing:
                        return
                    assert self.request is not None
                    pending = memoryview(self.request)
                while pending:
                    written = stream.write(pending)
                    if not written:
                        raise BrokenPipeError("stdin closed")
                    pending = pending[written:]
                pending.release()
                with self.changed:
                    self.request = None
                    self.changed.notify_all()
                    if self.single_use:
                        return  # The worker needs EOF, even on a zero-page batch.

    def _receive(self) -> None:
        assert self.proc.stdout is not None
        with self.proc.stdout as stream:
            while chunk := stream.read(65536):
                with self.changed:
                    if len(self.output) + len(chunk) > _MAX_OUTPUT:
                        raise SpiderError("Spider exceeded the client output limit")
                    if self.single_use:
                        self.output.extend(chunk)
                        continue
                    self.remaining -= chunk.count(b"\n")
                    if self.remaining < 0 or (not self.remaining and not chunk.endswith(b"\n")):
                        raise SpiderError("unexpected Spider output")
                    self.output.extend(chunk)
                    if not self.remaining:
                        self.changed.notify_all()
        with self.changed:
            self.eof = True
            self.changed.notify_all()

    def _errors(self) -> None:
        assert self.proc.stderr is not None
        with self.proc.stderr as stream:
            while chunk := stream.read(65536):
                if len(self.stderr) + len(chunk) > 1024**2:
                    raise SpiderError("Spider exceeded the client output limit on stderr")
                self.stderr.extend(chunk)

    def _stop(self) -> None:
        with self.changed:
            self.closing = True
            self.changed.notify_all()

    def close_streams(self) -> None:
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            if stream is not None:
                stream.close()

    def abort(self) -> None:
        if self.inherited:
            return  # The finalizer must never signal the parent's worker.
        self._stop()
        self.proc.kill()
        self.proc.wait()
        deadline = time.monotonic() + (0 if self.single_use else min(1, self.timeout))
        for thread in self.threads:
            thread.join(timeout=max(0, deadline - time.monotonic()))
        self.close_streams()
        self.request = None
        self.output.clear()

    def _timeout(self) -> SpiderError:
        return SpiderError(f"Spider {self.mode} timed out after {self.timeout}s")

    def finish(self, deadline: float) -> int:
        premature = False
        if not self.single_use:
            with self.changed:
                premature = self.eof or self.proc.poll() is not None
                self._stop()
        try:
            code = self.proc.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as exc:
            raise self._timeout() from exc
        for thread in self.threads:
            thread.join(timeout=max(0, deadline - time.monotonic()))
            if thread.is_alive():
                raise self._timeout()
        if self.fault:
            raise SpiderError(self.fault)
        if self.single_use:
            return code  # The batch caller checks the exit status.
        _check_exit(code, self.stderr, self.mode)
        if premature:
            raise SpiderError(f"Spider {self.mode} exited before the session ended")
        return code

    def exchange(self, data: bytearray, count: int) -> bytearray:
        deadline = time.monotonic() + self.timeout
        with self.changed:
            if not self.fault and not self.eof and count:
                self.request = data
                self.remaining = count
                self.changed.notify_all()
                ready = self.changed.wait_for(
                    lambda: (
                        self.fault is not None or self.eof
                        or (self.request is None and not self.remaining)
                    ),
                    timeout=max(0, deadline - time.monotonic()),
                )
                if not ready:
                    raise self._timeout()
            if self.fault:
                raise SpiderError(self.fault)
            if not self.eof:
                output, self.output = self.output, bytearray()
                return output
        # A rejected schema can terminate the process before its first reply.
        self.finish(deadline)
        raise SpiderError(f"Spider {self.mode} closed stdout before the session ended")


_SessionT = TypeVar("_SessionT", bound="_BatchSession")


class _BatchSession:
    def __init__(self, client: Spider, mode: str, options: tuple[str, ...] = ()):
        self._lock = threading.Lock()
        self._entered = self._issues = False
        try:
            self._pipes = _Pipes([client.binary, "batch", mode, *options], client.timeout)
        except OSError as error:
            raise SpiderError(f"cannot run Spider ({error})") from error
        self._abort = weakref.finalize(self, self._pipes.abort)

    @contextmanager
    def _operation(self, *, closing: bool = False) -> Iterator[None]:
        if self._pipes.inherited:
            raise SpiderError(f"Spider {self._pipes.mode} session belongs to another process")
        if not self._lock.acquire(blocking=False):
            raise SpiderError(f"Spider {self._pipes.mode} session is busy")
        try:
            if not closing and not self._abort.alive:
                raise SpiderError(f"Spider {self._pipes.mode} session is closed")
            yield
        finally:
            self._lock.release()

    def __enter__(self: _SessionT) -> _SessionT:
        with self._operation():
            if self._entered:
                raise SpiderError(f"Spider {self._pipes.mode} session already entered")
            self._entered = True
            return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if self._pipes.inherited:
            return
        if exc_type is None:
            self.close()
        else:
            with self._operation(closing=True):
                self._abort()

    def _exchange(
        self, pages: Iterable[str | ArchivePage], key: str, parse: Callable[[object], T]
    ) -> list[Page[T]]:
        with self._operation():
            data, count = _frames(pages, archive=self._pipes.mode == "links")
            try:
                raw = self._pipes.exchange(data, count)
                results = _replies(raw, count, self._pipes.mode, key, parse)
                self._issues |= any(not result.ok for result in results)
                return results
            except BaseException:
                self._abort()
                raise

    def close(self) -> None:
        """Finish the stream and verify the exit status over every call."""
        if self._pipes.inherited:
            return
        with self._operation(closing=True):
            if not self._abort.alive:
                return
            try:
                code = self._pipes.finish(time.monotonic() + self._pipes.timeout)
                if bool(code) != self._issues:
                    raise SpiderError("Spider exit status disagrees with its replies")
                self._abort.detach()
            except BaseException:
                self._abort()
                raise


class ExtractionSession(_BatchSession):
    """A single fixed-rule worker opened by Spider.extract_session()."""

    def __init__(
        self,
        client: Spider,
        *,
        schema: str | os.PathLike[str] | None = None,
        baseline: str | os.PathLike[str] | None = None,
        memory: str | os.PathLike[str] | None = None,
        recover_at: int | None = None,
    ):
        options = _extract_options(schema, baseline, memory, recover_at)
        self._parse = partial(_rows, recovery=recover_at is not None)
        super().__init__(client, "extract", options)

    def extract_many(self, pages: Iterable[str]) -> list[Page[list[Row]]]:
        """Send one bounded batch, retaining individual errors in page order."""
        return self._exchange(pages, "rows", self._parse)

    def extract(self, html: str) -> list[Row]:
        """Return a single page's rows or raise SpiderError for a rejected page."""
        return self.extract_many([html])[0].unwrap()


class JsonLdSession(_BatchSession):
    """One JSON-LD reader opened by Spider.jsonld_session()."""

    def __init__(self, client: Spider, *, type_name: str | None = None):
        super().__init__(client, "jsonld", _jsonld_options(type_name))

    def jsonld_many(self, pages: Iterable[str]) -> list[Page[JsonLdReport]]:
        """Keep complete, partial and empty reports and page errors in input order."""
        return self._exchange(pages, "jsonld", _jsonld)

    def jsonld(self, html: str) -> JsonLdReport:
        """Return a report with any issues or raise SpiderError for a rejected page."""
        return self.jsonld_many([html])[0].unwrap()


class MarkdownSession(_BatchSession):
    """A full-page or main-content converter opened by Spider.markdown_session()."""

    def __init__(self, client: Spider, *, main: bool = False):
        super().__init__(client, "markdown", _flag("main", main))

    def markdown_many(self, pages: Iterable[str]) -> list[Page[str]]:
        """Keep empty output and page errors distinct in input order."""
        return self._exchange(pages, "markdown", _string)

    def markdown(self, html: str) -> str:
        """Return Markdown, including empty output, or raise for a rejected page."""
        return self.markdown_many([html])[0].unwrap()


class ArchiveSession(_BatchSession):
    """One offline link resolver opened by Spider.archive_session()."""

    def __init__(self, client: Spider):
        super().__init__(client, "links")

    def archive_links(self, pages: Iterable[ArchivePage]) -> list[Page[list[str]]]:
        """Use each page's URL and retain individual errors in input order."""
        return self._exchange(pages, "links", _strings)

    def links(self, html: str, base_url: str) -> list[str]:
        """Resolve one page or raise SpiderError if the worker rejects it."""
        return self.archive_links([{"url": base_url, "html": html}])[0].unwrap()
