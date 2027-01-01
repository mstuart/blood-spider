"""Read one saved page with the WCXB article or mixed-site settings."""

import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BENCH.parent / "bindings/python"), str(BENCH)]
from blood_spider import Spider
from webmain.run import engine, plain


def _result(text, kind):
    if text is None or text == "":
        return "", "empty"
    if not isinstance(text, str):
        return "", "error"
    if kind == "mixed":
        text = plain(text, engine())
    return (text, "ok") if text.strip() else ("", "empty")


def read_spider(binary: Path, html: str, kind: str, retry: bool) -> tuple[str, str]:
    # The local binding validates batch replies and distinguishes an empty body
    # from a rejected page, an invalid reply or a failed process.
    try:
        reader = Spider(binary.resolve(), timeout=30)
        if kind == "article":
            large = len(html.encode("utf-8")) > 2 * 1024**2
            text = reader.article(html, resolve_streams=retry, large_file=large).text
        elif kind == "mixed":
            text = reader.markdown(html, focus=True, large_file=True)
        else:
            return "", "error"
        return _result(text, kind)
    except Exception:
        return "", "error"


def read_trafilatura(html: str, kind: str) -> tuple[str, str]:
    try:
        from trafilatura import extract

        fmt = {"article": "txt", "mixed": "markdown"}[kind]
        text = extract(html, output_format=fmt, include_comments=False)
        return _result(text, kind)
    except Exception:
        return "", "error"
