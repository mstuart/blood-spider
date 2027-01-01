"""Compare two Spider prose readers and Trafilatura on generated postback forms."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

VERSION = "2.4.0"
READERS = ("before", "spider", "trafilatura")
STORY = (
    "For the first time in many years the town will open the old mill to visitors on Sunday morning. Guides will meet each group at the gate by the river.",
    "The team spent the winter fixing the wooden wheel and clearing mud from the narrow stream. Water can now reach the mill even when the river runs low.",
    "Local farmers will bring bags of grain to show how the mill works. Children can take a small sack of fresh flour home to bake bread with their families.",
)


def fixtures():
    def table(content, first=""):
        return f"<table><tbody><tr>{first}<td>{content}</td></tr></tbody></table>"

    def post(content):
        return f"<form method='post'><input type='hidden' name='__VIEWSTATE'>{content}</form>"

    a, b, c = (f"<p>{line}</p>" for line in STORY)
    body = a + b + c
    grid = table(body)
    menu = "<td><a href='/'>Town index</a></td>"
    extra = "<p>The library will host a book sale next week to help pay for a new reading room on the ground floor.</p>"
    quote = f"{a}<blockquote>{b}</blockquote>{c}"
    inline = body.replace("wooden wheel", "<em>wooden</em> <a href='/parts'>wheel</a>")
    readable = {
        "ordinary": post(f"<div>{body}</div>"),
        "cell": post(grid),
        "wrapper": post(table(f"<main><section>{body}</section></main>", menu)),
        "nested": post(table(table(f"<div>{body}</div>", menu))),
        "quote": post(table(quote, menu)),
        "inline": post(table(inline.replace("grain", "grain<span hidden>Draft</span>"))),
    }
    negatives = {
        "two-columns": post(table(body, f"<td>{body}</td>")),
        "split-story": post(table(c, f"<td>{a}{b}</td>")),
        "competing-text": post(extra + extra + grid),
        "missing-state": post(grid).replace("__VIEWSTATE", "other"),
        "wrong-method": post(grid).replace("'post'", "'get'"),
        "text-input": post(grid + "<input type='text'>"),
        "button": post("<button>Vote</button>" + grid),
        "textbox": post(grid + "<div role='textbox'>Reply</div>"),
        "header": post(table(body, "<th>Report</th>")),
        "grid": post(grid.replace("<table>", "<table role='grid'>")),
        "hidden-row": post(grid.replace("<tr>", "<tr hidden>")),
        "sidebar": post(grid.replace("<td>", "<td class='sidebar'>")),
        "navigation-paragraph": post(table(a + b + c.replace("<p>", "<p class='nav'>"))),
        "offscreen": post(table(f"<section style='position:fixed;left:-9999px;top:-9999px'>{body}</section>")),
        "offscreen-inline": post(table(a + b + "<p><strong><span style='position:fixed;left:-9999px;top:-9999px'>" + STORY[2] + "</span></strong></p>")),
        "navigation-inline": post(table(a + b + "<p><span class='nav'>" + STORY[2] + "</span></p>")),
        "switch-inline": post(table(a + b + "<p><span role='switch'>" + STORY[2] + "</span></p>")),
        "slider-quote": post(table(a + b + "<blockquote><span role='slider'>" + STORY[2] + "</span></blockquote>")),
        "preview-form": post(grid).replace("<form ", "<form class='preview' "),
        "outer-navigation": f"<div class='nav'>{post(grid)}</div>",
    }
    for name, html in (readable | negatives).items():
        yield name, f"<!doctype html><html><body>{html}</body></html>", name in readable


def digest(data):
    return hashlib.sha256(data).hexdigest()


def words(text):
    return re.findall(r"\w+", text.casefold())


def require(valid, message):
    if not valid:
        raise ValueError(message)


def score(evidence):
    cases = list(fixtures())
    require(set(evidence) == {name for name, _, _ in cases}, "fixture set changed")
    totals = {reader: dict(exact=0, empty=0, no_result=0) for reader in READERS}
    for name, html, readable in cases:
        row = evidence[name]
        require(row["html_sha256"] == digest(html.encode()), f"{name} input changed")
        require(set(row) == {"html_sha256", *READERS}, f"{name} reader set changed")
        for reader in READERS:
            raw = row[reader]
            if reader == "trafilatura":
                # Trafilatura can also return None on an internal parse failure.
                if raw is None:
                    totals[reader]["no_result"] += 1
                    continue
                require(type(raw) is str, f"{name} invalid Trafilatura output")
                text = raw
            else:
                text = raw["stdout"]
                code = raw["exit"]
                require(type(text) is str and type(code) is int and raw["stderr"] == "" and
                        ((code == 0 and text.strip()) or (code == 1 and text == "")),
                        f"{name} {reader} failed: {raw!r}")
            if readable:
                totals[reader]["exact"] += int(words(text) == words(" ".join(STORY)))
            else:
                totals[reader]["empty"] += int(text == "")
    n = sum(readable for _, _, readable in cases)
    return dict(readable=n, negative=len(cases) - n, readers=totals)


def cli(binary, *args):
    return subprocess.run([binary, *args], capture_output=True, encoding="utf-8", timeout=15)


def measure(before, spider):
    import trafilatura
    require(trafilatura.__version__ == VERSION, f"expected Trafilatura {VERSION}")
    binaries = {"before": before.resolve(), "spider": spider.resolve()}
    tools = {"trafilatura": VERSION}
    for key, binary in binaries.items():
        version = cli(binary, "--version")
        version.check_returncode()
        tools[key] = dict(version=version.stdout.strip(), sha256=digest(binary.read_bytes()))
    evidence = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name, html, _ in fixtures():
            path = Path(tmp) / (name + ".html")
            path.write_bytes(html.encode())
            row = {"html_sha256": digest(path.read_bytes())}
            for key, binary in binaries.items():
                result = cli(binary, "prose", path)
                row[key] = dict(exit=result.returncode, stdout=result.stdout, stderr=result.stderr)
            row["trafilatura"] = trafilatura.extract(html, include_comments=False)
            evidence[name] = row
    return dict(tools=tools, evidence=evidence, summary=score(evidence))


def checksum(report):
    return digest(json.dumps(report, sort_keys=True, separators=(",", ":")).encode())


def verify(report):
    require(report["tools"]["trafilatura"] == VERSION, "wrong Trafilatura version")
    for reader in ("before", "spider"):
        tool = report["tools"][reader]
        require(re.fullmatch(r"spider \d+\.\d+\.\d+", tool["version"]) and
                re.fullmatch(r"[0-9a-f]{64}", tool["sha256"]), f"invalid {reader} identity")
    require(score(report["evidence"]) == report["summary"], "score mismatch")
    data = {k: v for k, v in report.items() if k != "sha256"}
    require(checksum(data) == report["sha256"], "report checksum mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("before", "spider", "output", "verify"):
        parser.add_argument("--" + flag, type=Path)
    args = parser.parse_args()
    inputs = (args.before, args.spider, args.output)
    if args.verify and not any(inputs):
        report = json.loads(args.verify.read_text(encoding="utf-8"))
        verify(report)
    elif not args.verify and all(inputs):
        report = measure(args.before, args.spider)
        report["sha256"] = checksum(report)
        verify(report)
        with args.output.open("x", encoding="utf-8") as out:
            json.dump(report, out, indent=2, sort_keys=True)
            out.write("\n")
    else:
        parser.error("use --verify FILE or --before PATH --spider PATH --output FILE")
    print(json.dumps(report["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
