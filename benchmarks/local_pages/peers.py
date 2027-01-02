"""Read one saved page with the WCXB article or mixed-site settings."""

from contextlib import ExitStack, contextmanager
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BENCH.parent / "bindings/python"), str(BENCH)]
from blood_spider import Spider, SpiderError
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


@contextmanager
def persistent_spider(binary):
    """Reuse one worker per option set. Keep the other modes usable on failure."""
    client = Spider(binary, timeout=30)
    sessions = {}

    def read(path, html, kind, retry):
        if path != binary or kind not in ("article", "mixed"):
            raise ValueError("unexpected persistent reader configuration")
        mixed = kind == "mixed"
        large = mixed or len(html.encode("utf-8")) > 2 * 1024**2
        key = (kind, large, retry and not mixed)
        try:
            if key not in sessions:
                if mixed:
                    sessions[key] = client.markdown_session(focus=True, large_file=True)
                else:
                    sessions[key] = client.article_session(resolve_streams=retry, large_file=large)
            worker = sessions[key]
            text = worker.markdown(html) if mixed else worker.article(html).text
        except SpiderError as exc:
            # A rejected page leaves the worker aligned. The binding aborts a
            # broken exchange, so start its replacement only on the next page.
            if exc.page_error is None:
                sessions.pop(key, None)
            return "", "error"
        except OSError:
            sessions.pop(key, None)
            return "", "error"
        try:
            return _result(text, kind)
        except Exception:
            return "", "error"

    try:
        yield read
    finally:
        try:
            with ExitStack() as pending:
                for worker in sessions.values():
                    pending.callback(worker.close)
        except (SpiderError, OSError) as exc:
            # The CLI prints a report only after every final exit check passes.
            raise ValueError("Spider session failed at shutdown") from exc


def read_trafilatura(html: str, kind: str) -> tuple[str, str]:
    try:
        from trafilatura import extract

        fmt = {"article": "txt", "mixed": "markdown"}[kind]
        text = extract(html, output_format=fmt, include_comments=False)
        return _result(text, kind)
    except Exception:
        return "", "error"
