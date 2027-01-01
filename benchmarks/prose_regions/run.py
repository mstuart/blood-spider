"""Compare Spider prose Markdown with two saved readers on the development regions."""

import argparse
import json
import platform
import subprocess
import sys
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "regions"))
import development as dev
from development import digest, ex, f1, require

MANIFEST = "354c8c6e8282c8ffd7fe5cfeeb0e3e34d28aa0b0eda4f53e14347960c67752e0"
REFERENCES = "85c950d027c04b1c1746b227e3d350672b48be07a73d42a6415dc9004e7fe5a0"
MODES = {"prose": [], "prose_title": ["--include-title"]}
MAIN = "spider_0.38.0"
PEER = "trafilatura_2.4.0"
PAIRS = [(a, b) for a in MODES for b in (MAIN, PEER)] + [("prose_title", "prose")]


def baseline():
    data, first = dev.baseline()
    require(digest((dev.HERE / "manifest.json").read_bytes()) == MANIFEST, "manifest changed")
    raw = (dev.HERE / "references.json").read_bytes()
    require(digest(raw) == REFERENCES, "references report changed")
    # The pinned 0.38 report is a patch against 0.33, not against the previous patch.
    changes = json.loads(raw, object_pairs_hook=ex.unique)["changes"]
    return data, {
        k: {MAIN: changes.get(k, page["candidate"]), PEER: page["trafilatura"]}
        for k, page in first.items()
    }


def summarize(rows, prior, cohort):
    require(list(rows) == list(prior) and rows.keys() == cohort.keys(), "wrong pages or order")
    pages, styles = {}, defaultdict(list)
    for key, page in rows.items():
        require(page.keys() == MODES.keys(), "wrong reader modes")
        pages[key] = {**page, **prior[key]}
        styles[cohort[key][7]].append(key)
        counts = {}
        for row in pages[key].values():
            dev.check_row(row, cohort[key][5])
            require(counts.setdefault(row[4], row[:3]) == row[:3], "different counts on identical output")

    def describe(keys):
        scores, paired = {}, {}
        for reader in (*MODES, MAIN, PEER):
            statuses = Counter(pages[k][reader][3] for k in keys)
            scores[reader] = {
                "statuses": {s: statuses[s] for s in ex.STATUSES},
                "zero_tokens": sum(pages[k][reader][0] == 0 for k in keys),
            }
        for metric, n in dev.METRICS.items():
            values = {}
            for reader, score in scores.items():
                points = {k: f1(pages[k][reader], cohort[k][5], n) for k in keys}
                values[reader] = points
                score[metric] = {"site_f1": mean(ex.sites(points, cohort)), "page_f1": mean(points.values())}
            for a, b in PAIRS:
                delta = {k: values[a][k] - values[b][k] for k in keys}
                paired.setdefault(f"{a}_minus_{b}", {})[metric] = {
                    "site_difference": mean(ex.sites(delta, cohort)),
                    "page_difference": mean(delta.values()),
                    "better": sum(d > 0 for d in delta.values()),
                    "worse": sum(d < 0 for d in delta.values()),
                    "tied": sum(d == 0 for d in delta.values()),
                }
        return {
            "pages": len(keys),
            "sites": len({cohort[k][0] for k in keys}),
            "readers": scores,
            "paired": paired,
        }

    return {**describe(rows), "by_style": {s: describe(keys) for s, keys in sorted(styles.items())}}


def report(name, sha, rows, prior, cohort):
    require(dev.SPIDER.fullmatch(name), "invalid version")
    require(ex.SHA.fullmatch(sha), "invalid binary digest")
    result = {
        "version": name,
        "binary_sha256": sha,
        "runner_sha256": digest(Path(__file__).read_bytes()),
        "source_sha256": ex.CORPUS,
        "manifest_sha256": MANIFEST,
        "first_sha256": dev.FIRST,
        "references_sha256": REFERENCES,
        "rows_sha256": ex.commitment(rows),
        "rows": rows,
        "summary": summarize(rows, prior, cohort),
    }
    result["report_sha256"] = ex.commitment(result)
    return result


def verify(saved, prior, cohort):
    expected = report(saved["version"], saved["binary_sha256"], saved["rows"], prior, cohort)
    require(ex.commitment(saved) == ex.commitment(expected), "report drift")


def observe(binary, path, flags, words, md):
    command = [binary, "prose", path, "--markdown", "--large-file", *flags]
    try:
        proc = subprocess.run(command, capture_output=True, timeout=ex.TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        return ex.counts(words, "", "timeout")
    if proc.returncode:
        blank = proc.returncode == 1 and not proc.stdout.strip()
        return ex.counts(words, "", "empty" if blank else "error")
    result = proc.stdout.decode()
    return ex.counts(words, result, "ok", md) if result.strip() else ex.counts(words, "", "empty")


def measure(binary, full, data, prior):
    plan = ex.protocol(data)
    require(platform.python_version() == plan["python"], "wrong Python version")
    for package in ("lxml", "markdown-it-py", "mdurl"):
        require(version(package) == plan["packages"][package], f"wrong {package} version")
    md = ex.engine()
    sha = digest(binary.read_bytes())
    name = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
    require(dev.SPIDER.fullmatch(name), "invalid version")
    rows = {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        stream = iter(ex.inputs(full, data))
        for expected in prior:
            try:
                key, source, words = next(stream)
                require(expected == key, "page order changed")
                path.write_bytes(source.encode())
                rows[key] = {
                    mode: observe(binary, path, flags, words, md) for mode, flags in MODES.items()
                }
            except Exception as error:
                error.add_note(f"Measurement aborted at region {expected}")
                raise
        require(next(stream, None) is None, "extra region")
    require(digest(binary.read_bytes()) == sha, "binary changed")
    return report(name, sha, rows, prior, data["retained"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("measure", "verify", "replay"):
        mode.add_argument("--" + flag, type=Path, metavar="REPORT")
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--full", type=Path)
    args = parser.parse_args()
    if args.verify and (args.spider or args.full):
        parser.error("--verify takes only the saved report")
    if not args.verify and not (args.spider and args.full):
        parser.error("provide --spider and --full for measurement or replay")
    if args.measure:
        require(not args.measure.exists(), "provide a new report path")
    data, prior = baseline()
    if not args.measure:
        saved = json.loads((args.verify or args.replay).read_bytes(), object_pairs_hook=ex.unique)
        verify(saved, prior, data["retained"])
        if args.verify:
            print(json.dumps(saved["summary"], indent=2))
            return
    now = measure(args.spider.resolve(strict=True), args.full, data, prior)
    if args.replay:
        require(now["rows"] == saved["rows"], "reader status, count or output digest changed")
        print(now["version"], "matched", saved["version"], "on all", len(prior), "pages")
    else:
        ex.base.save(args.measure, now)
        print(json.dumps(now["summary"], indent=2))


if __name__ == "__main__":
    main()
