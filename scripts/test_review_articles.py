"""Run with python3 -IBS scripts/test_review_articles.py ./spider."""

from contextlib import redirect_stderr
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
import review_articles as review


def check_replies():
    def reply(code, value):
        return subprocess.CompletedProcess([], code, json.dumps(value).encode())

    valid = reply(0, {"ok": True, "article": {"text": "Café, 水 and 3_4"}})
    page = str(ROOT / "examples/article.html")
    with patch.object(subprocess, "run", side_effect=[valid, reply(1, {"ok": False, "text": ""})]):
        row = review.inspect("spider", page)
    assert row["status"] == "prose_empty" and row["gap"] == 1, row
    for failure in (reply(1, {"ok": False, "error": "limit"}),
                    reply(1, {"ok": False, "text": "unexpected"}),
                    reply(0, {"ok": True, "text": ""}),
                    subprocess.CompletedProcess([], 0, b"{"),
                    reply(2, {}), subprocess.TimeoutExpired("spider", 15)):
        with patch.object(subprocess, "run", side_effect=[valid, failure]):
            row = review.inspect("spider", page)
        assert row["status"] == "error" and row["gap"] is None, row
        assert row["article_words"] == 4 and row["prose_words"] is None, row
        assert "Café" not in str(row) and "unexpected" not in str(row), row


def check_sessions(binary):
    page = str(ROOT / "examples/article.html")
    with patch.object(subprocess, "Popen", wraps=subprocess.Popen) as spawn:
        with review.persistent_readers(binary) as readers:
            for data, reason in (
                (b"\xff", "utf-8"),
                (b"x" * (2 * 1024**2 + 1), "2 MiB"),
                (b'"' * (2 * 1024**2), "4 MiB"),
            ):
                with patch.object(Path, "open", return_value=BytesIO(data)):
                    row = review.inspect(binary, page, readers)
                assert row["status"] == "error" and reason in row["error"], row
            spawn.assert_not_called()

            expected = review.inspect(binary, page, readers)
            assert expected["article_words"] == expected["prose_words"] == 23
            # The CLI rejects excessive nesting. Both sessions stay usable.
            with patch.object(Path, "open", return_value=BytesIO(b"<div>" * 1025)):
                row = review.inspect(binary, page, readers)
            assert row["status"] == "error" and row["gap"] is None, row
            assert row["article_error"] == row["prose_error"] == "reader reported an error", row
            assert review.inspect(binary, page, readers) == expected
        assert [call.args[0][1:] for call in spawn.call_args_list] == [
            ["batch", "article"], ["batch", "prose"],
        ]


def check_client_origin(binary):
    with patch.dict(sys.modules, {"blood_spider": Mock(__file__="/elsewhere/__init__.py")}):
        before = sys.path.copy()
        try:
            with review.persistent_readers(binary):
                raise AssertionError("accepted a different installed package")
        except ValueError as exc:
            assert "matching local client" in str(exc)
        assert sys.path == before


def check_worker_failure():
    class WorkerError(RuntimeError):
        page_error = None

    page = str(ROOT / "examples/article.html")
    start = Mock(side_effect=[WorkerError("details"), Mock()])
    with review.worker(start, lambda session, html: "restored", WorkerError) as article:
        readers = {"article": article, "prose": lambda html: "still working"}
        row = review.inspect("spider", page, readers)
        assert row["status"] == "error" and row["article_words"] is None, row
        assert row["article_error"] == "reader session failed" and row["prose_words"] == 2, row
        assert review.inspect("spider", page, readers)["status"] == "ok"


def check_missing_client():
    stderr = StringIO()
    with (
        patch.object(review, "__file__", str(ROOT / "examples/moved/review_articles.py")),
        patch.object(sys, "argv", ["review_articles.py", "--persistent", "--budget", "1", "file"]),
        redirect_stderr(stderr),
    ):
        try:
            review.main()
        except SystemExit as exc:
            assert exc.code == 2, exc
        else:
            raise AssertionError("missing client was accepted")
    assert "bindings/python/blood_spider" in stderr.getvalue(), stderr.getvalue()


def check_cli(binary):
    def run(budget, code, *names, omitted=0):
        def execute(*options):
            return subprocess.run(
                [sys.executable, "-IBS", "examples/review_articles.py", *options, "--budget", str(budget), *names],
                cwd=ROOT, env={**os.environ, "SPIDER_BIN": str(binary)}, capture_output=True, timeout=20)

        result = execute()
        persistent = execute("--persistent")
        assert result.returncode == persistent.returncode == code, (result, persistent)
        assert result.stdout == persistent.stdout, (result, persistent)
        assert result.stderr == persistent.stderr, (result, persistent)
        if omitted:
            assert result.stderr.startswith(f"{omitted} more".encode()), result
        return [json.loads(line) for line in result.stdout.splitlines()]

    article, guide, bike = "examples/article.html", "examples/harbor-guide.html", "examples/responsive.html"
    rows = run(2, 0, article, guide, bike)
    assert [r["file"] for r in rows] == [bike, guide], rows
    assert [r["gap"] for r in rows] == [23 / 89, 9 / 68], rows
    assert [r["article_words"] for r in rows] == [66, 68], rows
    assert [r["prose_words"] for r in rows] == [89, 59], rows
    assert [r["file"] for r in run(5, 0, "examples/prose.html", article)] == ["examples/prose.html", article]
    rows = run(3, 1, article, "examples/collection.html", "examples/marsh-update.html")
    assert [r["status"] for r in rows] == ["both_empty", "article_empty", "ok"], rows
    assert [r["gap"] for r in rows] == [None, 1, 0], rows
    missing = "examples/no-such-page.html"
    rows = run(2, 2, article, missing, "https://example.invalid/")
    assert [r["file"] for r in rows] == [missing, "https://example.invalid/"], rows
    assert all(r["status"] == "error" and r["gap"] is None for r in rows), rows
    assert run(1, 2, "examples/marsh-update.html", missing, omitted=1) == rows[:1]
    assert run(1, 2, article, missing, "https://example.invalid/", "examples/collection.html",
               "examples/marsh-update.html", omitted=3) == rows[:1]
    assert run(1, 0, "examples/prose.html", article)[0]["file"] == "examples/prose.html"
    assert run(0, 2, article) == []


if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve(strict=True)
    check_replies()
    check_sessions(binary)
    check_client_origin(binary)
    check_worker_failure()
    check_missing_client()
    check_cli(binary)
    print("Article review queue checks passed")
