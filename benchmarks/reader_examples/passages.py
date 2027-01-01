"""Rerun or verify the previously studied multilingual snippet comparison."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from quality import run as quality
from reader_snapshots import snapshot

check = quality.check
SPIDER, TRAF = quality.SPIDER, quality.TRAF


def summary(live, interval, languages):
    return dict(
        evidence_sha256=quality.fingerprint(live),
        readers={key: run["scores"]["all"] for key, run in live.items()},
        by_language={key: quality.snippets.report(run, languages)["by_language"] for key, run in live.items()},
        paired=interval,
    )


def replay():
    """Reconstruct the live rows using the recorded changes since the full 0.6 comparison."""
    data = json.loads(quality.RESULTS.read_bytes())["snippets"]
    inputs = {k: v for k, v in data.items() if k not in {"live", "previous", "comparison", "historical"}}
    check(quality.fingerprint(inputs) == quality.INPUT_PINS["snippets"], "snippet inputs changed")
    live = data["live"]
    quality.verify_run("snippets", TRAF, data, quality.baseline("snippets"))
    reader = live[SPIDER]
    ref = snapshot()["snippets"]
    check(reader["output_sha256"] == ref["previous_sha256"], "wrong earlier answers")
    build = json.loads((HERE / "combined.json").read_bytes())["build"]
    reader.update(version="spider 0.70.0", sha256=build["spider"], output_sha256=ref["output_sha256"])
    for row in ref["changes"]:
        i = row["index"]
        check(reader["rows"][i] == row["before"], "wrong previous count")
        reader["rows"][i] = row["after"]
        reader["digests"][i] = row["output_sha256"]
    for key, status in ref["resolved"].items():
        i = data["ids"].index(key)
        check(reader["status"][i] == status, "wrong previous status")
        reader["status"][i] = "ok"
    failures = {k: s for k, s in zip(data["ids"], reader["status"], strict=True) if s != "ok"}
    check(quality.fingerprint(failures) == ref["status_sha256"], "failure status drift")
    scores = quality.summary("snippets", reader["rows"], reader["status"])
    check({k: round(v, 10) for k, v in scores.items()} == ref["scores"], "snippet scores changed")
    reader["scores"] = {"all": scores}
    reader.pop("evidence_sha256")
    reader["evidence_sha256"] = quality.fingerprint(reader)
    return summary(live, quality.snippets.paired_interval(live), data["languages"])


def measure(binary, repo):
    quality.checked_versions()
    info = quality.articles.binary_info(binary)
    data = quality.measure("snippets", repo, binary, info)
    check(quality.articles.binary_info(binary) == info, "executable changed")
    return summary(data["live"], data["comparison"]["trafilatura"], data["languages"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--snippets", type=Path)
    args = parser.parse_args()
    if bool(args.spider) != bool(args.snippets):
        parser.error("pass both --spider and --snippets to measure")
    if args.spider:
        result = measure(args.spider.resolve(strict=True), args.snippets)
    else:
        result = replay()
        check(result == json.loads((HERE / "passages.json").read_bytes()), "recorded comparison drift")
    print(json.dumps(result, indent=2))
