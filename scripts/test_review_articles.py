"""Run with python3 -IBS scripts/test_review_articles.py ./spider."""

import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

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


def check_cli(binary):
    def run(budget, code, *names, omitted=0):
        result = subprocess.run(
            [sys.executable, "-IBS", "examples/review_articles.py", "--budget", str(budget), *names],
            cwd=ROOT, env={**os.environ, "SPIDER_BIN": str(binary)}, capture_output=True, timeout=20)
        assert result.returncode == code, result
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
    assert run(0, 2, article) == []


if __name__ == "__main__":
    check_replies()
    check_cli(Path(sys.argv[1]).resolve(strict=True))
    print("Article review queue checks passed")
