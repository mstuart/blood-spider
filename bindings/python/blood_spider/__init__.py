"""Extract from saved HTML or crawl live pages with the local Blood Spider CLI."""

from __future__ import annotations

import io
import json
import math
import os
import re
import select
import signal
import subprocess
import threading
import time
import weakref
from abc import abstractmethod
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import partial
from ipaddress import IPv4Address, IPv6Address
from typing import IO, Generic, Literal, TypedDict, TypeVar
from urllib.parse import unquote, urlsplit

from blood_spider._cli import default_binary as _default_binary

__all__ = [
    "ArchivePage", "ArchiveSession", "Article", "ArticleSession", "ArticleStream",
    "Collection", "CollectionStream", "CrawlArticle", "CrawlCollection", "CrawlPage", "CrawlStream",
    "ExtractionSession", "JsonLdIssue", "JsonLdItem", "JsonLdReport", "JsonLdSession",
    "MarkdownSession", "Page", "ProseSession", "Row", "Spider", "SpiderError",
]
T = TypeVar("T")


class ArchivePage(TypedDict):
    """Saved markup and the URL it came from. Neither field is fetched."""

    url: str
    html: str


@dataclass(frozen=True)
class CrawlPage:
    """One accepted page, with its final URL and depth from the seed."""

    url: str
    html: str
    status: int
    depth: int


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
        if (
            not isinstance(row, dict) or row.keys() != {"key", "ok", "data", "status"}
            or not _string(row["key"]) or type(row["ok"]) is not bool
        ):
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
                if item is _NUMBER:
                    continue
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
    """Spider could not run, returned a bad reply or rejected a single page.

    page_error holds the CLI reason for a rejected page and is None otherwise.
    """

    page_error: str | None = None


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
class CrawlArticle:
    """A nonempty story and the final URL of the page that supplied it."""

    source: str
    article: Article


@dataclass(frozen=True)
class CrawlCollection:
    """A nonempty collection and the final URL of the page that supplied it."""

    source: str
    collection: Collection


@dataclass(frozen=True)
class Page(Generic[T]):
    """An empty article, collection, prose or Markdown body has ok=False and retains its value."""

    ok: bool
    value: T | None = None
    error: str | None = None

    def unwrap(self) -> T:
        if self.value is None:
            error = SpiderError(f"Spider rejected the page ({self.error})")
            error.page_error = self.error
            raise error
        return self.value


def _string(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("expected a string")
    return value


def _strings(value: object) -> list[str]:
    if not isinstance(value, list):
        raise TypeError("expected a list")
    return [_string(item) for item in value]


def _reader_string(value: object) -> str:
    text = _string(value)
    text.encode("utf-8")  # Reject unpaired surrogates in JSON escapes.
    return text


def _article(value: object) -> Article:
    if (
        not isinstance(value, dict)
        or value.keys() != {"title", "author", "published", "canonical", "text", "blocks"}
        or type(value["blocks"]) is not int
        or not 0 <= value["blocks"] <= 20_000
    ):
        raise TypeError("invalid article")
    text = _reader_string(value["text"])
    if not _reader_blocks(text, value["blocks"]):
        raise TypeError("invalid article blocks")
    return Article(
        title=_reader_string(value["title"]),
        author=_reader_string(value["author"]),
        published=_reader_string(value["published"]),
        canonical=_reader_string(value["canonical"]),
        text=text,
        blocks=value["blocks"],
    )


def _reader_blocks(text: str, count: int) -> bool:
    # Bound the split even if a malformed reply contains millions of separators.
    parts = text.split("\n\n", count) if text else []
    return len(parts) == count and all(
        part.strip(" \t") and "\n" not in part and "\r" not in part for part in parts
    )


def _collection(value: object) -> Collection:
    if (
        not isinstance(value, dict)
        or value.keys() != {"text", "blocks", "region"}
        or value["region"] not in ("main", "document")
        or type(value.get("blocks")) is not int
        or not 0 <= value["blocks"] <= 20_000
    ):
        raise TypeError("invalid collection")
    text = _reader_string(value["text"])
    count = value["blocks"]
    if (not text and value["region"] != "document") or not _reader_blocks(text, count):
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


# The lines API only needs numeric values for JSON-LD script indices and
# counts (0..256). Keep all other numbers opaque, even very long integers
# and exponents that cannot be represented by int or Decimal.
_NUMBER = object()


def _line_number(token: str) -> object:
    return int(token) if len(token) <= 3 and token.isdecimal() else _NUMBER


def _decode(line: str, key: str, parse: Callable[[object], T], *, raw: bool = False) -> Page[T]:
    row = json.loads(
        line, object_pairs_hook=_unique, parse_constant=_invalid_number,
        parse_int=_line_number if raw else int,
        parse_float=_line_number if raw else (Decimal if key == "jsonld" else float),
    )
    if not isinstance(row, dict) or len(row) != 2 or type(row.get("ok")) is not bool:
        raise ValueError("invalid reply envelope")
    ok = row["ok"]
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


def _typed(key: str, parse: Callable[[object], T]) -> Callable[[str], tuple[bool, Page[T]]]:
    def decode(line: str) -> tuple[bool, Page[T]]:
        page = _decode(line, key, parse)
        return page.ok, page

    return decode


def _line(key: str, parse: Callable[[object], object]) -> Callable[[str], tuple[bool, str]]:
    def decode(line: str) -> tuple[bool, str]:
        return _decode(line, key, parse, raw=True).ok, line

    return decode


_MAX_OUTPUT = 64 * 1024**2
_PAGE_BYTES = 2 * 1024**2
# JSON escapes can take six bytes per input byte. Match the CLI's journal bound.
_CRAWL_FRAME = 6 * (_PAGE_BYTES + 8192) + 1024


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
    frame_limit = 4 * 1024**2
    batch_error = "split batches larger than 1000 pages or 16 MiB"
    for count, page in enumerate(pages, 1):
        if count > 1000:
            raise ValueError(batch_error)
        if archive:
            if not isinstance(page, dict) or page.keys() != {"url", "html"}:
                raise TypeError("expected an archive page with url and html")
            item = {"url": _string(page["url"]), "html": _string(page["html"])}
            minimum = len(item["url"]) + len(item["html"]) + len('{"url":"","html":""}')
        else:
            item = _string(page)
            minimum = len(item) + 2
        # Each character needs at least one UTF-8 byte. JSON escapes can need more.
        if minimum > frame_limit:
            raise ValueError(f"encoded page {count} exceeds 4 MiB")
        frame = json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(frame) > frame_limit:
            raise ValueError(f"encoded page {count} exceeds 4 MiB")
        if len(data) + len(frame) + 1 > 16 * 1024**2:
            raise ValueError(batch_error)
        data.extend(frame)
        data.append(10)
    return data, count


def _flag(name: str, enabled: bool) -> tuple[str, ...]:
    if type(enabled) is not bool:
        raise TypeError(f"{name} must be a boolean")
    return ("--" + name.replace("_", "-"),) if enabled else ()


def _article_options(resolve_streams: bool, large_file: bool) -> tuple[str, ...]:
    return _flag("resolve_streams", resolve_streams) + _flag("large_file", large_file)


def _markdown_options(main: bool, focus: bool, large_file: bool) -> tuple[str, ...]:
    options = _flag("main", main) + _flag("focus", focus) + _flag("large_file", large_file)
    if main and focus:
        raise ValueError("main and focus are mutually exclusive")
    return options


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
    output: bytes | bytearray, count: int, mode: str, decode: Callable[[str], tuple[bool, T]]
) -> tuple[list[T], bool]:
    # One extra separator is enough to reject a reply flood.
    lines = output.split(b"\n", count + 1)
    if len(lines) != count + 1 or lines[-1]:
        raise SpiderError(f"expected {count} newline-terminated replies")
    results: list[T] = []
    issues = False
    for index, raw in enumerate(lines[:-1], 1):
        try:
            ok, result = decode(raw.decode("utf-8"))
            results.append(result)
            issues |= not ok
        except (KeyError, ValueError, TypeError, RecursionError, InvalidOperation) as error:
            raise SpiderError(f"invalid {mode} reply for page {index}") from error
    return results, issues


class Spider:
    """One subprocess per call or explicit session. The timeout is in seconds."""

    def __init__(
        self, binary: str | os.PathLike[str] | None = None, *, timeout: float = 30,
        https_pool: str | os.PathLike[str] | None = None,
    ):
        self.binary = (
            os.fspath(binary)
            if binary is not None
            else os.getenv("SPIDER_BIN", _default_binary())
        )
        if not self.binary or "\0" in self.binary:
            raise ValueError("invalid Spider executable")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be positive and finite")
        self.timeout = timeout
        self._https_pool = None if https_pool is None else _string(os.fspath(https_pool))
        if self._https_pool is not None:
            path = self._https_pool
            if not path.strip() or path.lstrip().startswith("--") or "\0" in path or "://" in path:
                raise ValueError("invalid https_pool executable path")

    def _batch(
        self,
        mode: str,
        arg: str | None,
        pages: Iterable[str | ArchivePage],
        decode: Callable[[str], tuple[bool, T]],
        options: tuple[str, ...] = (),
        *,
        archive: bool = False,
    ) -> list[T]:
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
        results, issues = _replies(proc.stdout, count, mode, decode)
        if bool(proc.returncode) != issues:
            raise SpiderError("Spider exit status disagrees with its replies")
        return results

    def crawl_pages(
        self, url: str, *, follow: str | None = None, depth: int = 2, limit: int = 50,
        jobs: int | None = None, delay_ms: int | None = None, retries: int | None = None,
        window: int | None = None, rolling: bool = False, rolling_per_worker: bool = False,
        request_timeout_ms: int | None = None,
    ) -> CrawlStream:
        """Start a live crawl. Exhaust the iterator in a context manager to verify completion.

        A window requires delay_ms=0 and retries=0. For HTTPS windows, configure
        a trusted https_pool executable on Spider. Choose at most one rolling mode.
        """
        return CrawlStream(
            self, url, follow=follow, depth=depth, limit=limit, jobs=jobs, delay_ms=delay_ms,
            retries=retries, window=window, rolling=rolling, rolling_per_worker=rolling_per_worker,
            request_timeout_ms=request_timeout_ms,
        )

    def crawl_articles(
        self, url: str, *, follow: str | None = None, depth: int = 2, limit: int = 50,
        jobs: int | None = None, delay_ms: int | None = None, retries: int | None = None,
        window: int | None = None, rolling: bool = False, rolling_per_worker: bool = False,
        request_timeout_ms: int | None = None,
    ) -> ArticleStream:
        """Stream nonempty articles. Exhaust the iterator to detect an empty or failed crawl."""
        return ArticleStream(
            self, url, follow=follow, depth=depth, limit=limit, jobs=jobs, delay_ms=delay_ms,
            retries=retries, window=window, rolling=rolling, rolling_per_worker=rolling_per_worker,
            request_timeout_ms=request_timeout_ms,
        )

    def crawl_collections(
        self, url: str, *, filter_controls: bool = False, follow: str | None = None,
        depth: int = 2, limit: int = 50, jobs: int | None = None, delay_ms: int | None = None,
        retries: int | None = None, window: int | None = None, rolling: bool = False,
        rolling_per_worker: bool = False, request_timeout_ms: int | None = None,
    ) -> CollectionStream:
        """Stream nonempty collections, optionally filtering likely menus and controls."""
        return CollectionStream(
            self, url, filter_controls=filter_controls, follow=follow, depth=depth, limit=limit,
            jobs=jobs, delay_ms=delay_ms, retries=retries, window=window, rolling=rolling,
            rolling_per_worker=rolling_per_worker, request_timeout_ms=request_timeout_ms,
        )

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
        return self._batch("extract", None, pages, _typed("rows", parse), options)

    def extract_lines(
        self,
        pages: Iterable[str],
        *,
        schema: str | os.PathLike[str] | None = None,
        baseline: str | os.PathLike[str] | None = None,
        memory: str | os.PathLike[str] | None = None,
        recover_at: int | None = None,
    ) -> list[str]:
        """Return validated extraction replies in order, preserving digits and omitting LF."""
        options = _extract_options(schema, baseline, memory, recover_at)
        parse = partial(_rows, recovery=recover_at is not None)
        return self._batch("extract", None, pages, _line("rows", parse), options)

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
        return self._batch("css", selector, pages, _typed("values", _strings), options)

    def xpath_many(
        self, pages: Iterable[str], expression: str, *, repair_html: bool = False
    ) -> list[Page[list[str]]]:
        options = _flag("repair_html", repair_html)
        return self._batch("xpath", expression, pages, _typed("values", _strings), options)

    def links_many(self, pages: Iterable[str], base_url: str) -> list[Page[list[str]]]:
        return self._batch("links", base_url, pages, _typed("links", _strings))

    def archive_session(self) -> ArchiveSession:
        """Reuse one offline links worker across batches of saved pages."""
        return ArchiveSession(self)

    def archive_links(self, pages: Iterable[ArchivePage]) -> list[Page[list[str]]]:
        """Resolve same-origin links against each saved page's own URL in one batch."""
        return self._batch("links", None, pages, _typed("links", _strings), archive=True)

    def jsonld_session(self, *, type_name: str | None = None) -> JsonLdSession:
        """Reuse one offline worker with a fixed optional JSON-LD type filter."""
        return JsonLdSession(self, type_name=type_name)

    def jsonld_many(
        self, pages: Iterable[str], *, type_name: str | None = None
    ) -> list[Page[JsonLdReport]]:
        """Keep complete, partial and empty JSON-LD reports in page order."""
        options = _jsonld_options(type_name)
        return self._batch("jsonld", None, pages, _typed("jsonld", _jsonld), options)

    def jsonld_lines(self, pages: Iterable[str], *, type_name: str | None = None) -> list[str]:
        """Return validated JSON-LD replies in order, preserving digits and omitting LF."""
        options = _jsonld_options(type_name)
        return self._batch("jsonld", None, pages, _line("jsonld", _jsonld), options)

    def jsonld(self, html: str, *, type_name: str | None = None) -> JsonLdReport:
        """Read inline JSON-LD. Inspect issues before importing partial results."""
        return self.jsonld_many([html], type_name=type_name)[0].unwrap()

    def article_session(
        self, *, resolve_streams: bool = False, large_file: bool = False
    ) -> ArticleSession:
        """Reuse one offline article worker with fixed options across batches."""
        return ArticleSession(self, resolve_streams=resolve_streams, large_file=large_file)

    def article_many(
        self, pages: Iterable[str], *, resolve_streams: bool = False, large_file: bool = False
    ) -> list[Page[Article]]:
        """Keep articles, empty bodies and page errors in input order."""
        options = _article_options(resolve_streams, large_file)
        return self._batch("article", None, pages, _typed("article", _article), options)

    def collection_many(
        self, pages: Iterable[str], *, filter_controls: bool = False, large_file: bool = False
    ) -> list[Page[Collection]]:
        options = _flag("filter_controls", filter_controls) + _flag("large_file", large_file)
        return self._batch("collection", None, pages, _typed("collection", _collection), options)

    def prose_session(
        self, *, markdown: bool = False, large_file: bool = False
    ) -> ProseSession:
        """Reuse a worker to read article bodies in text or Markdown."""
        return ProseSession(self, markdown=markdown, large_file=large_file)

    def prose_many(
        self, pages: Iterable[str], *, markdown: bool = False, large_file: bool = False
    ) -> list[Page[str]]:
        options = _flag("markdown", markdown) + _flag("large_file", large_file)
        key = "markdown" if markdown else "text"
        return self._batch("prose", None, pages, _typed(key, _reader_string), options)

    def markdown_session(
        self, *, main: bool = False, focus: bool = False, large_file: bool = False
    ) -> MarkdownSession:
        """Reuse one offline worker with a fixed Markdown mode across batches."""
        return MarkdownSession(self, main=main, focus=focus, large_file=large_file)

    def markdown_many(
        self, pages: Iterable[str], *, main: bool = False, focus: bool = False, large_file: bool = False
    ) -> list[Page[str]]:
        options = _markdown_options(main, focus, large_file)
        return self._batch("markdown", None, pages, _typed("markdown", _reader_string), options)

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

    def article(
        self, html: str, *, resolve_streams: bool = False, large_file: bool = False
    ) -> Article:
        """Use resolve_streams=True to retry empty bodies from fragments in saved HTML."""
        return self.article_many(
            [html], resolve_streams=resolve_streams, large_file=large_file
        )[0].unwrap()

    def collection(
        self, html: str, *, filter_controls: bool = False, large_file: bool = False
    ) -> Collection:
        return self.collection_many(
            [html], filter_controls=filter_controls, large_file=large_file
        )[0].unwrap()

    def prose(self, html: str, *, markdown: bool = False, large_file: bool = False) -> str:
        """Read the article body, excluding the headline and surrounding page where possible."""
        return self.prose_many([html], markdown=markdown, large_file=large_file)[0].unwrap()

    def markdown(
        self, html: str, *, main: bool = False, focus: bool = False, large_file: bool = False
    ) -> str:
        """Use main=True to omit likely navigation and other surrounding content.

        Use focus=True alone for experimental content block selection.

        >>> Spider().markdown("<nav>Home</nav>", main=True)
        ''
        """
        return self.markdown_many([html], main=main, focus=focus, large_file=large_file)[0].unwrap()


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
    """Each thread owns one pipe. No pipe I/O holds the condition."""

    def __init__(self, args: list[str], timeout: float, *, batch: bytearray | None = None):
        crawl = args[1] == "crawl"
        self.mode = "crawl" if crawl else args[2]
        self.single_use = crawl or batch is not None
        self.timeout = timeout
        self.changed = threading.Condition()
        self.closing = self.eof = False
        self.fault: str | None = None
        self.request = batch
        self.remaining = 0
        self.output = bytearray()
        self.frame = b""
        self.stderr = bytearray()
        self.owners: dict[IO[bytes], threading.Thread] = {}
        self.aborted = False
        self.cancelled = False
        self.inherited = False
        self.group = os.name == "posix"
        self.proc = subprocess.Popen(
            args, stdin=subprocess.DEVNULL if crawl else subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
            start_new_session=self.group,
        )
        try:
            _workers.add(self)
            tasks = ((self.proc.stdin, self._send),
                     (self.proc.stdout, self._read_pages if crawl else self._receive),
                     (self.proc.stderr, self._errors))
            for stream, task in tasks:
                if stream is None:  # Crawls use DEVNULL for stdin.
                    continue
                thread = threading.Thread(target=self._run, args=(task,), daemon=True)
                thread.start()
                self.owners[stream] = thread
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
            self._kill()

    def _kill(self) -> None:
        # Several pumps can fail while the caller aborts. Serialize the
        # signal and reap so none can target the group ID after reuse.
        # An exited but unreaped leader still anchors the private group.
        with self.changed:
            if self._exit_state() == "reaped":
                return
            if self.group:
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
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
                    if self.aborted:
                        return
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

    def _chunks(self, stream: IO[bytes]) -> Iterator[bytes]:
        # A helper can retain a write end after the CLI exits. On POSIX,
        # periodically check for cancellation without closing a live reader.
        poller = select.poll() if hasattr(select, "poll") else None
        if poller is not None:
            poller.register(stream, select.POLLIN)
        while not self.aborted:
            if poller is not None and not poller.poll(40 if self.group else 500):
                continue
            chunk = stream.read(65536)
            if not chunk or self.aborted:
                return
            yield chunk

    def _receive(self) -> None:
        assert self.proc.stdout is not None
        with self.proc.stdout as stream:
            for chunk in self._chunks(stream):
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

    def _read_pages(self) -> None:
        # Only start another bounded readline when the consumer requests a page.
        # The unbuffered pipe remains available to close_streams after fork.
        assert self.proc.stdout is not None
        with io.BufferedReader(self.proc.stdout) as stream:
            while True:
                with self.changed:
                    self.changed.wait_for(lambda: self.closing or self.remaining)
                    if self.closing:
                        return
                raw = stream.readline(_CRAWL_FRAME + 1)
                if len(raw) > _CRAWL_FRAME:
                    raise SpiderError("crawl frame exceeds the size limit")
                if raw and not raw.endswith(b"\n"):
                    raise SpiderError("unterminated crawl frame")
                with self.changed:
                    if self.closing:
                        return
                    self.eof = not raw
                    self.frame = raw
                    del raw
                    self.remaining = 0
                    self.changed.notify_all()
                    if self.eof:
                        return

    def read_page(self, deadline: float) -> bytes:
        with self.changed:
            self.remaining = 1
            self.changed.notify_all()
            ready = self.changed.wait_for(
                lambda: self.cancelled or self.fault is not None or self.eof or not self.remaining,
                timeout=max(0, deadline - time.monotonic()),
            )
            if self.cancelled:
                raise StopIteration
            if not ready:
                raise self._timeout()
            if self.fault:
                raise SpiderError(self.fault)
            frame, self.frame = self.frame, b""
            return frame

    def _errors(self) -> None:
        assert self.proc.stderr is not None
        with self.proc.stderr as stream:
            for chunk in self._chunks(stream):
                if len(self.stderr) + len(chunk) > 1024**2:
                    raise SpiderError("Spider exceeded the client output limit on stderr")
                self.stderr.extend(chunk)

    def _stop(self) -> None:
        with self.changed:
            self.closing = True
            self.changed.notify_all()

    def close_streams(self) -> None:
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            if stream is None:
                continue
            # FileIO can release the GIL between taking its descriptor and
            # the system call. Closing it here could let a delayed thread
            # read or write the next child's pipe. Each live owner closes
            # its own stream on exit. After fork there are no pump threads.
            owner = self.owners.get(stream)
            if self.inherited or owner is None or not owner.is_alive():
                stream.close()

    def abort(self) -> None:
        if self.inherited:
            return  # The finalizer must never signal the parent's worker.
        self.aborted = True
        self._stop()
        self._kill()
        grace = 0 if self.single_use else min(1, self.timeout)
        if self.mode == "crawl" or (self.single_use and self.group):
            grace = min(0.1, self.timeout)
        deadline = time.monotonic() + grace
        for thread in self.owners.values():
            thread.join(timeout=max(0, deadline - time.monotonic()))
        self.close_streams()
        self.request = None
        self.output.clear()
        self.frame = b""

    def _timeout(self) -> SpiderError:
        return SpiderError(f"Spider {self.mode} timed out after {self.timeout}s")

    def _wait_time(self, deadline: float) -> float:
        remaining = max(0, deadline - time.monotonic())
        if self.mode != "crawl":
            return remaining
        # A crawl can be cancelled even after stdout EOF while waiting
        # for diagnostics or process exit. Only the consumer may reap it.
        if self.cancelled:
            raise StopIteration
        return min(remaining, 0.05)

    def _join_pipes(self, deadline: float) -> None:
        for thread in self.owners.values():
            while thread.is_alive():
                thread.join(timeout=self._wait_time(deadline))
                if thread.is_alive() and time.monotonic() >= deadline:
                    raise self._timeout()

    def _exit_state(self) -> Literal["exited", "reaped"] | None:
        if not self.group:
            return "reaped" if self.proc.poll() is not None else None
        if self.proc.returncode is not None:
            return "reaped"
        # poll() would reap the group leader. Where a non-reaping check
        # isn't available, rely on stdout EOF to detect premature exit.
        if hasattr(os, "waitid") and hasattr(os, "WNOWAIT"):
            flags = os.WEXITED | os.WNOHANG | os.WNOWAIT
            try:
                if os.waitid(os.P_PID, self.proc.pid, flags) is not None:
                    return "exited"
            except ChildProcessError:  # Already reaped, e.g. SIGCHLD ignored.
                self.proc.poll()
                return "reaped"
        return None

    def finish(self, deadline: float) -> int:
        premature = False
        if not self.single_use:
            with self.changed:
                premature = self.eof or self._exit_state() is not None
                self._stop()
        if self.group:
            # Keep the group leader unreaped until all pumps finish. A
            # helper can keep pipes open after the CLI exits and must still
            # be cancellable on timeout without risking a reused group ID.
            self._join_pipes(deadline)
        while True:
            try:
                code = self.proc.wait(timeout=self._wait_time(deadline))
                break
            except subprocess.TimeoutExpired as exc:
                if time.monotonic() >= deadline:
                    raise self._timeout() from exc
        if not self.group:
            self._join_pipes(deadline)
        if self.fault:
            raise SpiderError(self.fault)
        if self.single_use:
            return code  # The caller checks the exit status.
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


_SessionT = TypeVar("_SessionT", bound="_Worker")


class _Worker:
    def __init__(self, client: Spider, args: list[str]):
        self._lock = threading.Lock()
        self._entered = False
        try:
            self._pipes = _Pipes([client.binary, *args], client.timeout)
        except OSError as error:
            raise SpiderError(f"cannot run Spider ({error})") from error
        self._abort = weakref.finalize(self, self._pipes.abort)

    @contextmanager
    def _operation(self, *, allow_closed: bool = False) -> Iterator[None]:
        if self._pipes.inherited:
            raise SpiderError(f"Spider {self._pipes.mode} session belongs to another process")
        if not self._lock.acquire(blocking=False):
            raise SpiderError(f"Spider {self._pipes.mode} session is busy")
        try:
            if not allow_closed and not self._abort.alive:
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
        if exc_type is None or self._pipes.mode == "crawl":
            self.close()
        else:
            with self._operation(allow_closed=True):
                self._abort()

    @abstractmethod
    def close(self) -> None:
        ...


class _BatchSession(_Worker):
    def __init__(self, client: Spider, mode: str, options: tuple[str, ...] = ()):
        self._issues = False
        super().__init__(client, ["batch", mode, *options])

    def _exchange(
        self, pages: Iterable[str | ArchivePage], decode: Callable[[str], tuple[bool, T]]
    ) -> list[T]:
        with self._operation():
            data, count = _frames(pages, archive=self._pipes.mode == "links")
            try:
                raw = self._pipes.exchange(data, count)
                results, issues = _replies(raw, count, self._pipes.mode, decode)
                self._issues |= issues
                return results
            except BaseException:
                self._abort()
                raise

    def close(self) -> None:
        """Finish the stream and verify the exit status over every call."""
        if self._pipes.inherited:
            return
        with self._operation(allow_closed=True):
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
        return self._exchange(pages, _typed("rows", self._parse))

    def extract_lines(self, pages: Iterable[str]) -> list[str]:
        """Return original extraction replies without LF, including page errors."""
        return self._exchange(pages, _line("rows", self._parse))

    def extract(self, html: str) -> list[Row]:
        """Return a single page's rows or raise SpiderError for a rejected page."""
        return self.extract_many([html])[0].unwrap()


class JsonLdSession(_BatchSession):
    """One JSON-LD reader opened by Spider.jsonld_session()."""

    def __init__(self, client: Spider, *, type_name: str | None = None):
        super().__init__(client, "jsonld", _jsonld_options(type_name))

    def jsonld_many(self, pages: Iterable[str]) -> list[Page[JsonLdReport]]:
        """Keep complete, partial and empty reports and page errors in input order."""
        return self._exchange(pages, _typed("jsonld", _jsonld))

    def jsonld_lines(self, pages: Iterable[str]) -> list[str]:
        """Return original JSON-LD replies without LF, including page errors."""
        return self._exchange(pages, _line("jsonld", _jsonld))

    def jsonld(self, html: str) -> JsonLdReport:
        """Return a report with any issues or raise SpiderError for a rejected page."""
        return self.jsonld_many([html])[0].unwrap()


class ArticleSession(_BatchSession):
    """Read stories and metadata with options fixed when opening Spider.article_session()."""

    def __init__(
        self, client: Spider, *, resolve_streams: bool = False, large_file: bool = False
    ):
        super().__init__(client, "article", _article_options(resolve_streams, large_file))

    def article_many(self, pages: Iterable[str]) -> list[Page[Article]]:
        """Keep articles, empty bodies and page errors in input order."""
        return self._exchange(pages, _typed("article", _article))

    def article(self, html: str) -> Article:
        """Return an article even if its body is empty, or raise for a rejected page."""
        return self.article_many([html])[0].unwrap()


class ProseSession(_BatchSession):
    """Read article bodies in a format fixed when opening Spider.prose_session()."""

    def __init__(self, client: Spider, *, markdown: bool = False, large_file: bool = False):
        options = _flag("markdown", markdown) + _flag("large_file", large_file)
        self._key = "markdown" if markdown else "text"
        super().__init__(client, "prose", options)

    def prose_many(self, pages: Iterable[str]) -> list[Page[str]]:
        """Preserve the order of successful, empty and rejected pages."""
        return self._exchange(pages, _typed(self._key, _reader_string))

    def prose(self, html: str) -> str:
        return self.prose_many([html])[0].unwrap()


class MarkdownSession(_BatchSession):
    """A fixed Markdown conversion mode opened by Spider.markdown_session()."""

    def __init__(
        self, client: Spider, *, main: bool = False, focus: bool = False, large_file: bool = False
    ):
        options = _markdown_options(main, focus, large_file)
        super().__init__(client, "markdown", options)

    def markdown_many(self, pages: Iterable[str]) -> list[Page[str]]:
        """Keep empty output and page errors distinct in input order."""
        return self._exchange(pages, _typed("markdown", _reader_string))

    def markdown(self, html: str) -> str:
        """Return Markdown, including empty output, or raise for a rejected page."""
        return self.markdown_many([html])[0].unwrap()


class ArchiveSession(_BatchSession):
    """One offline link resolver opened by Spider.archive_session()."""

    def __init__(self, client: Spider):
        super().__init__(client, "links")

    def archive_links(self, pages: Iterable[ArchivePage]) -> list[Page[list[str]]]:
        """Use each page's URL and retain individual errors in input order."""
        return self._exchange(pages, _typed("links", _strings))

    def links(self, html: str, base_url: str) -> list[str]:
        """Resolve one page or raise SpiderError if the worker rejects it."""
        return self.archive_links([{"url": base_url, "html": html}])[0].unwrap()


def _crawl_origin(url: str) -> tuple[str, str, int]:
    if len(_string(url).encode("utf-8")) > 8192 or re.search(r"[\x00-\x20\x7f\\]", url):
        raise ValueError("invalid crawl URL")
    parts = urlsplit(url)
    if (
        parts.scheme not in ("http", "https") or not parts.hostname
        or parts.username is not None or parts.port == 0 or parts.netloc.endswith(":")
    ):
        raise ValueError("expected an HTTP(S) URL without credentials")
    if ":" in parts.hostname:
        host = IPv6Address(parts.hostname).compressed
    else:
        host = parts.hostname.encode("idna").decode("ascii")
        # The CLI interprets a numeric final label as IPv4 and expands short forms.
        last = unquote(host).lower().removesuffix(".").rsplit(".", 1)[-1]
        if re.fullmatch(r"[0-9]+|0x[0-9a-f]*", last):
            IPv4Address(parts.hostname)
    return parts.scheme, host, parts.port or (443 if parts.scheme == "https" else 80)


class _CrawlIterator(_Worker, Iterator[T]):
    """Shared scheduling, bounded JSONL transport and process lifetime."""

    _flags: tuple[str, ...] = ()
    _kind = "page"

    def __init__(
        self, client: Spider, url: str, *, follow: str | None = None, depth: int = 2, limit: int = 50,
        jobs: int | None = None, delay_ms: int | None = None, retries: int | None = None,
        window: int | None = None, rolling: bool = False, rolling_per_worker: bool = False,
        request_timeout_ms: int | None = None,
    ):
        self._origin = _crawl_origin(url)
        if type(depth) is not int or not 0 <= depth <= 32:
            raise ValueError("depth must be an integer from 0 to 32")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer from 1 to 1000")
        args = ["crawl", url, "--stream", "--depth", str(depth), "--limit", str(limit)]
        if follow is not None:
            if (
                not _string(follow).strip() or follow.lstrip().startswith("--")
                or "\0" in follow or len(follow.encode("utf-8")) > 512
            ):
                raise ValueError("invalid follow selector")
            args.extend(["--follow", follow])
        secure = self._origin[0] == "https"
        if secure and client._https_pool is not None:
            args.extend(["--https-pool", client._https_pool])
        for name, value, low, high in (
            ("jobs", jobs, 1, 16), ("delay_ms", delay_ms, 0, 60000), ("retries", retries, 0, 5),
        ):
            if value is not None:
                if type(value) is not int or not low <= value <= high:
                    raise ValueError(f"{name} must be an integer from {low} to {high}")
                args.extend(["--" + name.replace("_", "-"), str(value)])
        if request_timeout_ms is not None:
            if type(request_timeout_ms) is not int or not 1 <= request_timeout_ms <= 120_000:
                raise ValueError("request_timeout_ms must be an integer from 1 to 120000")
            args.extend(["--timeout-ms", str(request_timeout_ms)])
        if window is not None:
            minimum = 2 if jobs is None else jobs  # Spider's default is two jobs.
            maximum = 64 if secure else 16
            if type(window) is not int or not minimum <= window <= maximum:
                raise ValueError(f"window must be an integer from {minimum} to {maximum}")
            if delay_ms != 0 or retries != 0:
                raise ValueError("window requires delay_ms=0 and retries=0")
            if secure and client._https_pool is None:
                raise ValueError("HTTPS windows require Spider(https_pool=...)")
            args.extend(["--window", str(window)])
        modes = _flag("rolling", rolling) + _flag("rolling_per_worker", rolling_per_worker)
        if modes:
            if len(modes) > 1:
                raise ValueError("choose either rolling or rolling_per_worker")
            if window is None:
                raise ValueError("rolling modes require a window")
            if secure and rolling_per_worker:
                raise ValueError("rolling_per_worker requires HTTP")
            args.extend(modes)
        self._limit = limit
        self._depth = depth
        self._last_depth = -1
        self._seen: set[str] = set()
        super().__init__(client, [*args, *self._flags])

    @abstractmethod
    def _page(self, row: object) -> T:
        ...

    def _read(self, raw: bytes) -> T:
        row = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_invalid_number)
        return self._page(row)

    def close(self) -> None:
        """Cancel the crawl, including any next() waiting on another thread."""
        if self._pipes.inherited:
            return
        # Wake the consumer before waiting for its lock. Serialize cleanup
        # with final exit checks so we never signal a reaped process group.
        with self._pipes.changed:
            self._pipes.cancelled = True
            self._pipes.changed.notify_all()
        with self._lock:
            self._abort()

    def __next__(self) -> T:
        with self._operation(allow_closed=True):
            if not self._abort.alive:
                raise StopIteration
            try:
                deadline = time.monotonic() + self._pipes.timeout
                raw = self._pipes.read_page(deadline)
                if raw:
                    try:
                        return self._read(raw)
                    except (TypeError, ValueError, RecursionError) as exc:
                        raise SpiderError(f"invalid crawl {self._kind} {len(self._seen) + 1}") from exc
                code = self._pipes.finish(deadline)
                if self._pipes.cancelled:
                    raise StopIteration
                if code:
                    detail = self._pipes.stderr[:512].decode("utf-8", "replace").strip()
                    raise SpiderError(f"Spider crawl exited with {code} {detail}".rstrip())
                if not self._seen:
                    if self._kind == "page":
                        raise SpiderError("Spider crawl returned no seed page")
                    raise SpiderError(f"Spider crawl returned no {self._kind} records")
                self._abort.detach()
            except BaseException:
                self._abort()
                raise
            raise StopIteration


class CrawlStream(_CrawlIterator[CrawlPage]):
    """A single live CLI crawl. Iterating to EOF checks its final exit status."""

    def _page(self, row: object) -> CrawlPage:
        if not isinstance(row, dict) or row.keys() != {"url", "html", "status", "depth"}:
            raise ValueError("unexpected crawl fields")
        url, html = _string(row["url"]), _string(row["html"])
        status, depth = row["status"], row["depth"]
        if (
            _crawl_origin(url) != self._origin or "#" in url or url in self._seen
            or len(html.encode("utf-8")) > _PAGE_BYTES or len(self._seen) >= self._limit
            or type(status) is not int or not 200 <= status < 300 or status == 206
            or type(depth) is not int or not 0 <= depth <= self._depth
            or (depth == 0 and self._seen)
            or not self._last_depth <= depth <= self._last_depth + 1
        ):
            raise ValueError("invalid crawl page")
        self._seen.add(url)
        self._last_depth = depth
        return CrawlPage(url, html, status, depth)


class _ReaderStream(_CrawlIterator[T]):
    def _payload(self, row: object) -> tuple[str, object]:
        # Readers can skip the seed and intermediate pages. Their JSONL has
        # no depth or status, so only check the emitted sources and budget.
        if not isinstance(row, dict) or row.keys() != {"source", self._kind}:
            raise ValueError("unexpected crawl reader fields")
        source = _string(row["source"])
        if (
            _crawl_origin(source) != self._origin or "#" in source or source in self._seen
            or len(self._seen) >= self._limit or (self._depth == 0 and self._seen)
        ):
            raise ValueError("invalid crawl source")
        return source, row[self._kind]


class ArticleStream(_ReaderStream[CrawlArticle]):
    """A live story stream opened by Spider.crawl_articles()."""

    _kind = "article"
    _flags = ("--articles",)

    def _page(self, row: object) -> CrawlArticle:
        source, payload = self._payload(row)
        article = _article(payload)
        if not article.text:
            raise ValueError("invalid article blocks")
        self._seen.add(source)
        return CrawlArticle(source, article)


class CollectionStream(_ReaderStream[CrawlCollection]):
    """A live collection stream opened by Spider.crawl_collections()."""

    _kind = "collection"

    def __init__(
        self, client: Spider, url: str, *, filter_controls: bool = False, follow: str | None = None,
        depth: int = 2, limit: int = 50, jobs: int | None = None, delay_ms: int | None = None,
        retries: int | None = None, window: int | None = None, rolling: bool = False,
        rolling_per_worker: bool = False, request_timeout_ms: int | None = None,
    ):
        self._flags = ("--collections", *_flag("filter_controls", filter_controls))
        super().__init__(
            client, url, follow=follow, depth=depth, limit=limit, jobs=jobs, delay_ms=delay_ms,
            retries=retries, window=window, rolling=rolling, rolling_per_worker=rolling_per_worker,
            request_timeout_ms=request_timeout_ms,
        )

    def _page(self, row: object) -> CrawlCollection:
        source, payload = self._payload(row)
        collection = _collection(payload)
        if not collection.text:
            raise ValueError("empty collection")
        self._seen.add(source)
        return CrawlCollection(source, collection)
