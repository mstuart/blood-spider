"""Check command help offline with python3 scripts/test_cli_help.py ./spider."""

import csv
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(executable):
    binary = Path(executable).resolve()

    def run(*args, stdin="", cwd=ROOT, code=0):
        result = subprocess.run(
            [binary, *args], cwd=cwd, input=stdin, capture_output=True,
            encoding="utf-8", timeout=10, check=False,
        )
        assert result.returncode == code, result
        if code == 0:
            assert not result.stderr, result
        else:
            assert not result.stdout, result
        return result.stdout

    global_help = run("--help")
    assert run("-h") == global_help
    assert global_help.startswith(run("--version").strip() + " ")
    commands = set(re.findall(r"^  spider (\w+)\b", global_help, re.MULTILINE))
    assert {"query", "crawl", "batch", "worker", "mcp", "frontier"} <= commands
    topics = {}
    for command in sorted(commands):
        text = run(command, "--help")
        assert text == run("help", command), command
        usage, details = text.split("\n\n", 1)
        assert usage.startswith(f"Usage\n  spider {command}"), text
        assert details.strip() and text.endswith("\n"), text
        for line in global_help.splitlines():
            if line.startswith("  spider "):
                assert (line in usage.splitlines()) == (line.split()[1] == command), text
        topics[command] = text

    assert "--memory MEMORY" in topics["extract"]
    assert "--paginate" in topics["crawl"]
    assert "examples/bookshop/books.json" in topics["crawl"]
    assert "Snapshots omit the page URL" in topics["record"]
    example = next(line for line in topics["extract"].splitlines() if line.strip().startswith('{"rows"'))
    assert json.loads(example)["fields"][0]["type"] == "absolute_url"
    for command in ("crawl", "extract"):
        assert "absolute_url" in topics[command]
    for command in ("crawl", "fetch"):
        assert "http://127.0.0.1:8765/original.html" in topics[command]
        assert "--timeout-ms" in topics[command]
    for args in (
        ("missing", "--help"), ("help", "missing"), ("help", "query INPUT"),
        ("query", "--bad"), ("query", "--help", "extra"), ("help", "query", "extra"),
        ("extract", "examples/original.html", "--help"), ("--version", "--help"),
        ("batch", "--bad"), ("frontier", "--bad"),
    ):
        run(*args, code=2)

    with tempfile.TemporaryDirectory() as folder:
        for filename in ("help", "-h", "./--help"):
            (Path(folder) / filename).write_text("<h1>Page</h1>", encoding="utf-8")
            assert run("markdown", filename, cwd=folder).strip() == "# Page"

        plan = '{"steps":[{"css":"article"},{"css":".price"}]}'
        assert plan in topics["query"]
        path = Path(folder) / "plan.json"
        path.write_text(plan, encoding="utf-8")
        answer = run("query", "examples/original.html", "--query", path)
        assert json.loads(answer) == {"count": 1, "values": ["29.00"]}

    table = run("extract", "examples/original.html", "--schema", "examples/product.json", "--format", "csv")
    row, = csv.DictReader(table.splitlines())
    assert (row["sku"], row["title"], row["price"]) == ("FN-01", "Field Notes", "29.00")
    assert "West Pier" in run("article", "examples/article.html", "--text")
    assert "# Crossing the harbor" in run("markdown", "examples/harbor-guide.html", "--main")
    assert json.loads(run("discover", "examples/discover.html"))["items"][0]["name"] == "Field Notes"
    reply = run("batch", "css", "h1", stdin='"<h1>Fern</h1>"\n')
    assert json.loads(reply) == {"ok": True, "values": ["Fern"]}
    print(f"Both help forms passed for {len(commands)} commands and local examples")


if __name__ == "__main__":
    main(sys.argv[1])
