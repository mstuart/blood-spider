"""Extract from HTML strings with the local Blood Spider CLI."""

from __future__ import annotations

import json
import math
import os
import subprocess
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Generic, TypeVar

__all__ = ["Article", "Page", "Spider", "SpiderError"]
T = TypeVar("T")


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
class Page(Generic[T]):
    """An empty article or Markdown body has ok=False and retains its value."""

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


def _decode(raw: bytes, key: str, parse: Callable[[object], T]) -> Page[T]:
    row = json.loads(raw.decode("utf-8"))
    if not isinstance(row, dict) or type(row.get("ok")) is not bool:
        raise ValueError("invalid status")
    ok = row["ok"]
    if "error" in row:
        if ok or key in row or not _string(row["error"]):
            raise ValueError("invalid error")
        return Page(False, error=row["error"])
    value = parse(row[key])
    if key in ("values", "links"):
        expected = True
    else:
        expected = bool(value.text if isinstance(value, Article) else value)
    if ok != expected:
        raise ValueError("inconsistent status")
    return Page(ok, value)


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
    ) -> list[Page[T]]:
        args = [self.binary, "batch", mode]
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
            proc = subprocess.run(
                args,
                check=False,
                input=bytes(data),
                capture_output=True,
                timeout=self.timeout,
            )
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

    def markdown(self, html: str) -> str:
        return self.markdown_many([html])[0].unwrap()
