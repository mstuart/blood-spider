"""Measure the development sites. This runner never scores the reserve."""

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from random import Random
from statistics import mean
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "manifest.json"
PIN = "d2e812e393ddff129bbc865930f89f482aa13b3094ab5f1992b9433238a17604"
READERS = ("article", "text", "markdown", "trafilatura_md")
TOKEN = re.compile(
    r"[\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af]|(?:(?![\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af])\w)+"
)


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(value):
    return sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def select():
    raw = MANIFEST.read_bytes()
    require(digest(raw) == PIN, "manifest changed")
    data = json.loads(raw)
    a = data["groups"]["development"]
    b = data["groups"]["reserve"]
    require(not set(a).intersection(b), "duplicate ID")
    require(not {x[0] for x in a.values()}.intersection(x[0] for x in b.values()), "shared domain")
    require(len(a) + len(b) + len(data["excluded"]) == 545, "unexpected sample size")
    return a


def plain(markdown, engine):
    from lxml import html

    body = engine.render(markdown)
    tree = html.fragment_fromstring(body, create_parent=True, parser=html.HTMLParser(no_network=True))
    for node in tree.xpath(".//script|.//style|.//template|.//noscript"):
        node.drop_tree()
    return " ".join(tree.itertext())


def tokens(value):
    return TOKEN.findall(unicodedata.normalize("NFKC", value).casefold())


def ngrams(words, n):
    return Counter(zip(*(words[i:] for i in range(n))))


def counts(gold, output, status, engine=None):
    current = tokens(plain(output, engine) if engine else output)
    hits = [sum((ngrams(gold, n) & ngrams(current, n)).values()) for n in (1, 4)]
    return [len(current), *hits, status, digest(output)]


def f1(row, size, n):
    den = max(0, size - n + 1) + max(0, row[0] - n + 1)
    return 2 * row[1 if n == 1 else 2] / den if den else 0.0


def interval(diffs):
    points = list(diffs.values())
    rng = Random(230545)
    stats = []
    for _ in range(10000):
        draw = rng.choices(points, k=len(points))
        stats.append(sum(value for value, _ in draw) / sum(n for _, n in draw))
    stats.sort()
    return [stats[249], stats[9749]]


def summarize(records, cohort):
    require(set(records) == set(cohort), "wrong membership")
    result = {}
    for reader in READERS:
        rows = []
        for key in sorted(cohort):
            entry = records[key]
            n = entry["words"]
            row = entry[reader]
            count, hit, quad, status, sha = row
            require(
                all(type(i) is int and i >= 0 for i in [count, hit, quad, n]), "negative or invalid count"
            )
            require(hit <= min(count, n) and quad <= max(0, hit - 3), "impossible overlap")
            require(status in ("ok", "empty", "error", "timeout"), "unknown status")
            require(re.fullmatch(r"[0-9a-f]{64}", sha), "incorrect digest")
            require(status == "ok" or (not count and sha == digest("")), "nonempty failure")
            rows.append((row, n))
        result[reader] = {
            "f1": mean(f1(row, n, 1) for row, n in rows),
            "four": mean(f1(row, n, 4) for row, n in rows),
            "empty": sum(not row[0] for row, _ in rows),
            "errors": sum(row[3] in ("timeout", "error") for row, _ in rows),
        }
    for a, b in [("article", "text"), ("markdown", "trafilatura_md")]:
        sites = defaultdict(list)
        for key in sorted(cohort):
            row = records[key]
            sites[cohort[key][0]].append(f1(row[a], row["words"], 1) - f1(row[b], row["words"], 1))
        result[a]["paired95"] = interval({k: (sum(v), len(v)) for k, v in sites.items()})
    return result


def extract(binary, path, source, reader):
    if reader in ("article", "markdown"):
        cmd = [binary, reader, path]
        if reader == "article":
            cmd.append("--text")
        try:
            run = subprocess.run(cmd, capture_output=True, timeout=30, check=False)
        except subprocess.TimeoutExpired:
            return "", "timeout"
        if run.returncode != 0:
            return (
                "",
                "empty"
                if reader == "article" and run.returncode == 1 and not run.stdout.strip()
                else "error",
            )
        output = run.stdout.decode("utf-8")
    else:
        from trafilatura import extract as read

        output = (
            read(source, output_format="txt" if reader == "text" else "markdown", include_comments=False)
            or ""
        )
    return (output, "ok") if output.strip() else ("", "empty")


def engine():
    from markdown_it import MarkdownIt

    return MarkdownIt("commonmark").enable("table")


def measure(binary, corpus, cohort):
    sys.path.insert(0, str(HERE))
    from select_pages import checked_versions, pages

    checked_versions()
    packages = {k: version(k) for k in ("trafilatura", "lxml", "markdown-it-py", "mdurl")}
    require(packages["markdown-it-py"] == "4.0.0" and packages["mdurl"] == "0.1.2", "Markdown version")
    md = engine()
    identity = digest(binary.read_bytes())
    name = subprocess.check_output([binary, "--version"], timeout=10, text=True).strip()
    records = {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for key, page in pages(corpus):
            if key not in cohort:
                continue
            source = page["html"]
            target = page["groundtruth_content"]
            require(cohort[key][1:] == [digest(source), digest(target)], "fixture changed")
            gold = tokens(plain(target, md))
            path.write_bytes(source.encode())
            row = {"words": len(gold)}
            for reader in READERS:
                try:
                    value, status = extract(binary, path, source, reader)
                    row[reader] = counts(gold, value, status, md if reader in READERS[2:] else None)
                except Exception as error:  # noqa: BLE001 - count failed pages in the denominator
                    print(key, reader, type(error).__name__, file=sys.stderr)
                    row[reader] = counts(gold, "", "error")
            records[key] = row
    require(identity == digest(binary.read_bytes()), "reader changed during measurement")
    return {
        "reader": name,
        "binary": identity,
        "packages": packages,
        "membership": PIN,
        "rows": records,
        "scores": summarize(records, cohort),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path)
    parser.add_argument("--binary", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--create", type=Path)
    group.add_argument("--verify", type=Path)
    group.add_argument("--replay", type=Path)
    args = parser.parse_args()
    inputs = [args.corpus, args.binary]
    if (args.verify and any(inputs)) or (not args.verify and not all(inputs)):
        parser.error("provide --binary and --corpus for live runs only")
    cohort = select()
    if args.create:
        data = measure(args.binary.resolve(strict=True), args.corpus, cohort)
        with args.create.open("x") as f:
            json.dump(data, f, sort_keys=True, indent=2)
            f.write("\n")
    else:
        data = json.loads((args.verify or args.replay).read_bytes())
        require(data["membership"] == PIN, "wrong experiment")
        require(data["scores"] == summarize(data["rows"], cohort), "scores changed")
        if args.replay:
            now = measure(args.binary.resolve(strict=True), args.corpus, cohort)
            require(now["rows"] == data["rows"], "reader output changed")
    print(json.dumps(data["scores"], indent=2))


if __name__ == "__main__":
    main()
