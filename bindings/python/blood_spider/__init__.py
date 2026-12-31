"""Extract from HTML strings with the local Blood Spider CLI."""

from __future__ import annotations

import json
import math
import os
import subprocess
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Generic, Literal, TypeVar

__all__ = ["Article", "Collection", "Row", "Page", "Spider", "SpiderError"]
T = TypeVar("T")


@dataclass(frozen=True)
class Row:
    """Only accepted or recovered fields carry values. Inspect status for the rest."""

    key: str
    ok: bool
    data: dict[str, str | int | float | bool | None]
    status: dict[str, str]


def _rows(value: object) -> list[Row]:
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


def _unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON member")
    return fields


def _decode(raw: bytes, key: str, parse: Callable[[object], T]) -> Page[T]:
    row = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    if not isinstance(row, dict) or type(row.get("ok")) is not bool:
        raise ValueError("invalid status")
    ok = row["ok"]
    if "error" in row:
        if ok or key in row or not _string(row["error"]):
            raise ValueError("invalid error")
        return Page(False, error=row["error"])
    value = parse(row[key])
    if key == "rows":
        expected = all(item.ok for item in value)
    elif key in ("values", "links"):
        expected = True
    else:
        expected = bool(value.text if isinstance(value, (Article, Collection)) else value)
    if ok != expected:
        raise ValueError("inconsistent status")
    return Page(ok, value)


_MAX_OUTPUT = 64 * 1024**2


def _execute(args: list[str], data: bytearray, timeout: float) -> subprocess.CompletedProcess:
    """Drain both pipes while writing. Stop oversized replies before buffering them."""
    with subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as proc:
        assert proc.stdout is not None and proc.stderr is not None and proc.stdin is not None

        def read(stream, limit: int) -> bytes:
            output = stream.read(limit + 1)
            if len(output) > limit:
                proc.kill()
                raise SpiderError("Spider exceeded the client output limit")
            return output

        def send() -> None:
            try:
                with proc.stdin:
                    proc.stdin.write(data)
            except BrokenPipeError:
                # An invalid schema can be rejected before any input is read.
                pass

        with ThreadPoolExecutor(max_workers=3) as io:
            try:
                stdout = io.submit(read, proc.stdout, _MAX_OUTPUT)
                stderr = io.submit(read, proc.stderr, 1024**2)
                sent = io.submit(send)
                proc.wait(timeout=timeout)
            except BaseException:
                proc.kill()
                raise
            sent.result()
            return subprocess.CompletedProcess(args, proc.returncode, stdout.result(), stderr.result())


class Spider:
    """One subprocess per call. The timeout is in seconds."""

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
        pages: Iterable[str],
        key: str,
        parse: Callable[[object], T],
        options: tuple[str, ...] = (),
    ) -> list[Page[T]]:
        args = [self.binary, "batch", mode, *options]
        if mode in ("css", "xpath", "links"):
            arg = _string(arg)
            if not arg.strip() or "\0" in arg:
                raise ValueError("expected a nonempty selector or URL without NUL")
            args.append(arg)
        if isinstance(pages, str):
            raise TypeError("pass an iterable of HTML strings to a batch method")
        data = bytearray()
        count = 0
        for count, html in enumerate(pages, 1):
            frame = json.dumps(_string(html), ensure_ascii=False).encode("utf-8")
            if len(frame) > 4 * 1024**2:
                raise ValueError(f"encoded page {count} exceeds 4 MiB")
            data.extend(frame)
            data.append(10)
            if count > 1000 or len(data) > 16 * 1024**2:
                raise ValueError("split batches larger than 1000 pages or 16 MiB")
        try:
            proc = _execute(args, data, self.timeout)
        except subprocess.TimeoutExpired as error:
            raise SpiderError(
                f"Spider {mode} timed out after {self.timeout}s"
            ) from error
        except OSError as error:
            raise SpiderError(f"cannot run Spider ({error})") from error
        if proc.returncode not in (0, 1):
            detail = proc.stderr[:512].decode("utf-8", "replace").strip()
            raise SpiderError(
                f"Spider batch {mode} exited with {proc.returncode} {detail}".rstrip()
            )
        lines = proc.stdout.split(b"\n")
        if len(lines) != count + 1 or lines[-1]:
            raise SpiderError(f"expected {count} newline-terminated replies")
        results: list[Page[T]] = []
        for index, raw in enumerate(lines[:-1], 1):
            try:
                results.append(_decode(raw, key, parse))
            except (KeyError, ValueError, TypeError, RecursionError) as error:
                raise SpiderError(f"invalid {mode} reply for page {index}") from error
        if bool(proc.returncode) != any(not row.ok for row in results):
            raise SpiderError("Spider exit status disagrees with its replies")
        return results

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
        return self._batch("extract", None, pages, "rows", _rows, options)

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

    def css_many(self, pages: Iterable[str], selector: str) -> list[Page[list[str]]]:
        return self._batch("css", selector, pages, "values", _strings)

    def xpath_many(
        self, pages: Iterable[str], expression: str
    ) -> list[Page[list[str]]]:
        return self._batch("xpath", expression, pages, "values", _strings)

    def links_many(self, pages: Iterable[str], base_url: str) -> list[Page[list[str]]]:
        return self._batch("links", base_url, pages, "links", _strings)

    def article_many(self, pages: Iterable[str]) -> list[Page[Article]]:
        return self._batch("article", None, pages, "article", _article)

    def collection_many(
        self, pages: Iterable[str], *, filter_controls: bool = False
    ) -> list[Page[Collection]]:
        if type(filter_controls) is not bool:
            raise TypeError("filter_controls must be a boolean")
        options = ("--filter-controls",) if filter_controls else ()
        return self._batch("collection", None, pages, "collection", _collection, options)

    def markdown_many(self, pages: Iterable[str]) -> list[Page[str]]:
        return self._batch("markdown", None, pages, "markdown", _string)

    def css(self, html: str, selector: str) -> list[str]:
        return self.css_many([html], selector)[0].unwrap()

    def xpath(self, html: str, expression: str) -> list[str]:
        return self.xpath_many([html], expression)[0].unwrap()

    def links(self, html: str, base_url: str) -> list[str]:
        return self.links_many([html], base_url)[0].unwrap()

    def article(self, html: str) -> Article:
        return self.article_many([html])[0].unwrap()

    def collection(self, html: str, *, filter_controls: bool = False) -> Collection:
        return self.collection_many([html], filter_controls=filter_controls)[0].unwrap()

    def markdown(self, html: str) -> str:
        return self.markdown_many([html])[0].unwrap()
