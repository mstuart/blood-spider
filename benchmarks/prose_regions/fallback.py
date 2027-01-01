"""Check an explicit second read on empty prose results from the region study."""
import argparse
import json
import platform
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from prose_regions import run
from prose_regions.run import dev, digest, ex, f1, require


def summarize(strict, retry, cohort):
    keys = [key for key, row in strict.items() if row[3] == "empty"]
    require(list(retry) == keys, "retry only empty prose, in source order")
    for key in keys:
        dev.check_row(retry[key], cohort[key][5])
    result = {"pages": len(strict), "attempts": len(keys),
              "no_tokens_after_retry": sum(row[0] == 0 for row in retry.values())}
    combined = {**strict, **retry}
    for label, n in dev.METRICS.items():
        def points(rows):
            return {k: f1(rows[k], cohort[k][5], n) for k in rows}

        before, after = points(strict), points(combined)
        result[label] = {
            "site_f1_before": mean(ex.sites(before, cohort)),
            "site_f1_after": mean(ex.sites(after, cohort)),
            "page_f1_after": mean(after.values()),
            "higher": sum(after[k] > before[k] for k in keys),
            "lower": sum(after[k] < before[k] for k in keys),
            "unchanged": sum(after[k] == before[k] for k in keys),
            "below_half_after_retry": sum(after[k] < .5 for k in keys),
        }
    return result


def collect(binary, corpus, data, strict):
    plan = ex.protocol(data)
    require(platform.python_version() == plan["python"], "wrong Python version")
    for p in ("lxml", "markdown-it-py", "mdurl"):
        require(version(p) == plan["packages"][p], "wrong " + p)
    md = ex.engine()
    rows = {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for expected, (key, source, words) in zip(strict, ex.inputs(corpus, data), strict=True):
            require(key == expected, "region order changed")
            if strict[key][3] != "empty":
                continue
            path.write_bytes(source.encode())
            result = subprocess.run([binary, "markdown", path, "--main", "--large-file"],
                                    capture_output=True, timeout=ex.TIMEOUT)
            if result.returncode == 1 and not result.stdout.strip() and not result.stderr.strip():
                rows[key] = ex.counts(words, "", "empty")
            else:
                result.check_returncode()
                require(result.stdout.strip(), "unexpected blank Markdown")
                rows[key] = ex.counts(words, result.stdout.decode(), "ok", md)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prose", type=Path, required=True)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--full", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--measure", type=Path)
    mode.add_argument("--verify", type=Path)
    args = parser.parse_args()
    data, prior = run.baseline()
    cohort = data["retained"]
    saved = json.loads(args.prose.read_bytes(), object_pairs_hook=ex.unique)
    run.verify(saved, prior, cohort)
    strict = {k: page["prose"] for k, page in saved["rows"].items()}
    if args.verify:
        if args.spider or args.full:
            parser.error("--verify needs only the reports")
        recorded = json.loads(args.verify.read_bytes(), object_pairs_hook=ex.unique)
        rows = recorded["rows"]
    else:
        if not (args.spider and args.full):
            parser.error("supply --spider and --full")
        binary = args.spider.resolve(strict=True)
        require(digest(binary.read_bytes()) == saved["binary_sha256"], "different Spider builds")
        rows = collect(binary, args.full, data, strict)
        require(digest(binary.read_bytes()) == saved["binary_sha256"], "executable changed")
    report = dict(prose_sha256=saved["report_sha256"], runner_sha256=digest(Path(__file__).read_bytes()),
                  rows=rows, summary=summarize(strict, rows, cohort))
    report["sha256"] = ex.commitment(report)
    if args.verify:
        require(ex.commitment(recorded) == ex.commitment(report), "report drift")
    else:
        with args.measure.open("x", encoding="utf-8") as out:
            json.dump(report, out, indent=2)
            out.write("\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
