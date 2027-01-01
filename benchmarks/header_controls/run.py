"""Check saved stock counts after table headings move. All input is local.

Spider results store [field status, slot 1 value, slot 2 value]. The two
lxml readers only return the values. Verification needs just Python.
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

ARCHIVE = Path(__file__).with_name("results.json")
SCHEMA = dict(rows="tbody tr", key="id", fields=[
    dict(name="id", css=":scope", attr="data-slot"),
    dict(name="available", css="td:nth-child(2)", type="integer"),
])
LAYOUTS = ("colplain", "colbutton", "collink", "rowplain", "rowlink")
CHANGES = ("clean", "swap")
BRANCHES = ("Central", "Shore")
TARGET = [13, 23]  # Always in the original slot order, even when slot 1 now says Shore.
SOURCES = {"baseline": ("--baseline", "1.json"), "memory12": ("--memory", "12.json"),
           "memory21": ("--memory", "21.json")}
MODES = {"strict": (), "recover_75": ("--recover-at", "75")}
READERS = ("previous", "current", "migration")
PEERS = ("lxml.heading", "lxml.position")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def page(layout, day, swap=False):
    columns = ["Available", "On loan"]
    if swap and layout.startswith("col"):
        columns.reverse()

    def heading(label):
        if layout == "colbutton":
            return f'<button type="button">{label}</button>'
        if layout == "collink":
            return f'<a href="?order={label.lower().replace(" ", "-")}">{label}</a>'
        return label

    head = "".join(f'<th scope="col">{heading(label)}</th>' for label in columns)
    body = ""
    order = BRANCHES[::-1] if swap and layout.startswith("row") else BRANCHES
    for slot, branch in enumerate(order, 1):
        name = f'<a href="/branch/{branch.lower()}">{branch}</a>' if layout == "rowlink" else branch
        count = {"Central": 10, "Shore": 20}[branch] + day
        values = {"Available": count, "On loan": count + 60}
        cells = "".join(f"<td>{values[label]}</td>" for label in columns)
        body += f'<tr data-slot="{slot}"><th scope="row">{name}</th>{cells}</tr>'
    return f'<table><thead><tr><th scope="col">Branch</th>{head}</tr></thead><tbody>{body}</tbody></table>'


def fixture_digest():
    pages = [[page(kind, 1), page(kind, 2), page(kind, 3), page(kind, 3, True)] for kind in LAYOUTS]
    return hashlib.sha256(json.dumps([SCHEMA, pages, TARGET], sort_keys=True).encode()).hexdigest()


def peers(markup):
    from lxml import html

    doc = html.fromstring(markup)
    headings = [th.text_content() for th in doc.xpath("thead/tr/th")]
    rows = doc.xpath("tbody/tr")
    named = {row.xpath("normalize-space(th)"): row for row in rows}
    require(headings.count("Available") == 1 and len(named) == len(rows) == 2, "ambiguous table")
    column = headings.index("Available")
    return {"lxml.heading": [int(named[b][column].text_content()) for b in BRANCHES],
            "lxml.position": [int(row[1].text_content()) for row in rows]}


def record(binary, folder, layout):
    folder.mkdir()
    (folder / "schema.json").write_text(json.dumps(SCHEMA))

    def run(*args):
        subprocess.run([binary, *args], cwd=folder, capture_output=True, check=True, timeout=10)

    for day in (1, 2):
        (folder / "page.html").write_text(page(layout, day))
        run("record", "page.html", "--schema", "schema.json", "--output", f"{day}.json")
    for order in ("12", "21"):
        run("learn", f"{order[0]}.json", f"{order[1]}.json", "--approve", "--output", f"{order}.json")


def unpack(frame):
    rows = frame["rows"]
    require([row["key"] for row in rows] == ["1", "2"], "changed key or row count")
    statuses, values = [], []
    for row in rows:
        data, status = row["data"], row["status"]
        require(data["id"] == row["key"] and status["id"] == "ok", "changed slot")
        require(row["ok"] is (data["available"] is not None), "inconsistent row status")
        statuses.append(status["available"])
        values.append(data["available"])
    require(frame["ok"] is all(row["ok"] for row in rows), "inconsistent frame status")
    # Both slots undergo the same change. Refuse to collapse different statuses.
    require(statuses[0] == statuses[1], "different field statuses for the two branches")
    return [statuses[0], *values]


def replay(binary, folder, pages):
    frames = "".join(json.dumps(doc) + "\n" for doc in pages)
    for source, options in SOURCES.items():
        for mode, flags in MODES.items():
            proc = subprocess.run([binary, "batch", "extract", *options, *flags], cwd=folder,
                                  input=frames, text=True, capture_output=True, timeout=10)
            output = [json.loads(line, object_pairs_hook=unique) for line in proc.stdout.splitlines()]
            require(len(output) == len(pages) and proc.returncode == int(any(not f["ok"] for f in output)),
                    f"{binary} {source} {mode} inconsistent frame count or exit code {proc.stderr}")
            yield f"{source}.{mode}", [unpack(frame) for frame in output]


def measure(previous, current):
    import lxml

    builds = {}
    for label, binary in (("previous", previous), ("current", current)):
        version = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
        builds[label] = dict(version=version, sha256=hashlib.sha256(binary.read_bytes()).hexdigest())
    cases = {}
    with TemporaryDirectory() as tmp:
        for layout in LAYOUTS:
            pages = [page(layout, 3, change == "swap") for change in CHANGES]
            rows = [peers(doc) for doc in pages]
            old, new = Path(tmp) / (layout + "-old"), Path(tmp) / (layout + "-new")
            record(previous, old, layout)
            record(current, new, layout)
            # Read exactly the same previous CLI files, including both learned memories.
            for reader, binary, folder in (("previous", previous, old), ("current", current, new),
                                           ("migration", current, old)):
                for policy, results in replay(binary, folder, pages):
                    for row, result in zip(rows, results, strict=True):
                        row[f"{reader}.{policy}"] = result
            for change, row in zip(CHANGES, rows, strict=True):
                cases[f"{layout}.{change}"] = row
    return dict(builds=builds, lxml=lxml.__version__, fixtures_sha256=fixture_digest(),
                expected=TARGET, cases=cases, summary=summarize(cases))


def score(status, value, target):
    if status in ("drift", "candidate"):
        require(value is None, f"{status} exposed a value")
        return "withheld" if status == "drift" else "candidate"
    require(type(value) is int and status in ("ok", "recovered"), "invalid publication")
    if status == "ok":
        return "verified" if value == target else "wrong_ok"
    return "recovered" if value == target else "wrong_recovered"


def summarize(cases):
    summary = {key: Counter(verified=0, wrong_ok=0, recovered=0, wrong_recovered=0,
                            withheld=0, candidate=0) for key in READERS}
    summary.update({key: Counter(correct=0, wrong=0) for key in PEERS})
    for row in cases.values():
        for method, result in row.items():
            if method in PEERS:
                for value, target in zip(result, TARGET, strict=True):
                    require(type(value) is int, "invalid lxml value")
                    summary[method]["correct" if value == target else "wrong"] += 1
            else:
                status, *values = result
                counts = summary[method.split(".")[0]]
                counts.update(score(status, v, t) for v, t in zip(values, TARGET, strict=True))
    return summary


def expected(layout, change):
    positional = TARGET
    if change == "swap":
        positional = [73, 83] if layout.startswith("col") else [23, 13]
    row = {"lxml.heading": TARGET, "lxml.position": positional}
    for reader in READERS:
        for source in SOURCES:
            for mode in MODES:
                if change == "clean" or (reader == "previous" and not layout.endswith("plain")):
                    result = ["ok", *positional]
                elif layout.startswith("col") and source == "baseline" and mode == "recover_75":
                    result = ["recovered", *TARGET]
                else:
                    result = ["drift", None, None]
                row[f"{reader}.{source}.{mode}"] = result
    return row


def verify(report):
    require(report["fixtures_sha256"] == fixture_digest() and report["expected"] == TARGET,
            "changed inputs or answer key")
    require(re.fullmatch(r"\d+\.\d+\.\d+.*", report["lxml"]), "invalid lxml version")
    builds = report["builds"]
    require(set(builds) == {"previous", "current"}, "expected two builds")
    for info in builds.values():
        require(re.fullmatch(r"spider \d+\.\d+\.\d+", info["version"]) and
                re.fullmatch("[0-9a-f]{64}", info["sha256"]), "invalid build")
    require(builds["previous"]["sha256"] != builds["current"]["sha256"], "identical builds")
    cases = report["cases"]
    require(set(cases) == {f"{k}.{c}" for k in LAYOUTS for c in CHANGES}, "wrong cases")
    for key, row in cases.items():
        answers = expected(*key.split("."))
        require(set(row) == set(answers), f"{key} wrong methods")
        for method, answer in answers.items():
            require(row[method] == answer, f"{key} {method} expected {answer}, got {row[method]}")
    summary = summarize(cases)
    require(report["summary"] == summary and
            all(type(v) is int for counts in report["summary"].values() for v in counts.values()),
            "invalid summary")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--verify", nargs="?", const=ARCHIVE, type=Path, metavar="REPORT")
    args = parser.parse_args()
    if args.verify:
        if args.previous or args.spider:
            parser.error("use --verify separately")
        report = json.loads(args.verify.read_bytes(), object_pairs_hook=unique)
        print(json.dumps(verify(report), indent=2))
    else:
        if not args.previous or not args.spider:
            parser.error("supply --previous and --spider or use --verify")
        report = measure(args.previous.resolve(strict=True), args.spider.resolve(strict=True))
        verify(report)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
