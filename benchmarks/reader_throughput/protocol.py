"""Reconstruct and check a paired warm Markdown comparison using only the standard library."""

import argparse
import json
import re
import sys
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "webmain"
sys.path.insert(0, str(WEB))
import followup
import prospective
from run import PIN, digest, f1, require, select

READERS = ("spider", "trafilatura")
FRAME_PIN = "3af3b4d539ddfc731314c2f348d7d58f252a53f3e661511ab272ed2788bb4ed4"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(value):
    return digest(canonical(value))


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def inputs():
    later, ids, corpus = prospective.select()
    cohort = select() | later
    previous = {}
    for name, pin in (("results", followup.earlier.dev.FIRST), ("prospective-results", followup.BASE)):
        raw = (WEB / (name + ".json")).read_bytes()
        require(digest(raw) == pin, "archived reference counts changed")
        previous.update(json.loads(raw)["rows"])
    require(previous.keys() == cohort.keys() and len(previous) == 388, "wrong population")
    return cohort, previous, ids, corpus


def page_order(keys, number):
    return sorted(keys, key=lambda key: digest(f"{number}/{key}"))


def sample(cohort, sizes, smoke, all_known=False):
    require(len(sizes) == len(cohort) and fingerprint(sizes) == FRAME_PIN, "wrong frame sizes")
    require(all(type(n) is int and 0 < n <= 4 * 1024**2 for n in sizes), "frame exceeds limit")
    if all_known:
        require(not smoke, "choose --smoke or --all-known")
        return page_order(cohort, 0)
    ranked = sorted(zip(sizes, sorted(cohort), strict=True))
    chosen = []
    for start in range(0, len(ranked), 4):
        group = [key for _, key in ranked[start:start + 4]]
        chosen.append(min(group, key=lambda key: digest("reader-throughput/1/" + key)))
    ordered = page_order(chosen, 0)
    return ordered[:4] if smoke else ordered


def check_row(row, words, name):
    length, hits, four, status, sha = row
    require(all(type(x) is int and x >= 0 for x in (length, hits, four)), "invalid counts")
    shorter = min(words, length)
    require(hits <= shorter and four <= min(hits, max(0, shorter - 3)), "impossible overlap")
    require(not four or hits >= 4, "impossible four-gram")
    require(re.fullmatch("[0-9a-f]{64}", sha), "bad output digest")
    require(status in ("ok", "empty", "error" if name == "spider" else "none"), "invalid status")
    if status == "ok":
        require(sha != digest(""), "empty success")
    else:
        require(length == 0 and (status == "empty" or sha == digest("")), "nonempty failure")


def commitment(keys, rows, name):
    return fingerprint([[key, *rows[key][name][3:]] for key in keys])


def positive(value):
    require(type(value) is int and value > 0, "invalid elapsed nanoseconds")


def summarize(report, smoke):
    cohort, previous, _, corpus = inputs()
    sizes = report["frame_bytes"]
    keys = sample(cohort, sizes, smoke, report["environment"].get("all_known", False))
    rows = report["rows"]
    require(rows.keys() == set(keys), "missing or extra page")
    for key in keys:
        require(rows[key].keys() == set(READERS), "missing or extra reader")
        for name in READERS:
            check_row(rows[key][name], previous[key]["words"], name)

    startup = report["startup"]
    require(startup.keys() == set(READERS), "wrong startup readers")
    times = {name: [] for name in READERS}
    for name, (elapsed, sha) in startup.items():
        positive(elapsed)
        require(sha == commitment(keys[:1], rows, name), "first output drift")

    rounds = report["rounds"]
    require(len(rounds) == (2 if smoke else 6), "wrong round count")
    for i, pair in enumerate(rounds):
        order = READERS if i % 2 == 0 else READERS[::-1]
        ordered = page_order(keys, i + 1)
        for expected, (name, ns, sha) in zip(order, pair, strict=True):
            require(name == expected, "wrong reader order")
            positive(ns)
            require(sha == commitment(ordered, rows, name), "wrong page order or output drift")
            times[name].append(ns)

    summary = {}
    for name in READERS:
        values = [rows[k][name] for k in keys]
        summary[name] = {
            "median_wall_ns": median(times[name]),
            "median_pages_s": median(len(keys) * 1e9 / ns for ns in times[name]),
            "word_f1": mean(f1(rows[k][name], previous[k]["words"], 1) for k in keys),
            "four_f1": mean(f1(rows[k][name], previous[k]["words"], 4) for k in keys),
            "zero_tokens": sum(row[0] == 0 for row in values),
            "statuses": {s: sum(row[3] == s for row in values) for s in ("ok", "empty", "none", "error")},
        }
    ratios = [t / s for s, t in zip(times["spider"], times["trafilatura"], strict=True)]
    frame = dict(zip(sorted(cohort), sizes, strict=True))
    return {
        "smoke": smoke, "manifest_sha256": PIN, "corpus_sha256": corpus,
        "packages": prospective.protocol()["packages"],
        "pages": len(keys), "sites": len({cohort[k][0] for k in keys}),
        "frame_bytes_total": sum(frame[k] for k in keys),
        "frame_bytes_max": max(frame[k] for k in keys),
        "inputs_sha256": fingerprint([[k, *cohort[k]] for k in keys]),
        "rows_sha256": fingerprint(rows),
        "observations_sha256": fingerprint([report["environment"], startup, rounds]),
        "trafilatura_archive_differences": sum(rows[k]["trafilatura"] != previous[k]["trafilatura_md"]
                                                for k in keys),
        "paired_median_trafilatura_ns_over_spider_ns": median(ratios),
        "spider_faster_rounds": sum(r > 1 for r in ratios),
        **summary,
    }


def verify(report, smoke):
    require(set(report) == {"environment", "frame_bytes", "startup", "rounds", "rows", "summary"},
            "wrong report fields")
    env = report["environment"]
    fields = {"python", "platform", "spider", "binary_sha256", "client_sha256"}
    if "all_known" in env:
        require(env["all_known"] is True, "invalid all-known flag")
        fields.add("all_known")
    if "prose" in env:
        require(env["prose"] is True, "invalid prose flag")
        fields.add("prose")
    if "large_file" in env:
        require(env["large_file"] is True, "invalid large-file flag")
        fields.add("large_file")
    require(set(env) == fields,
            "wrong environment fields")
    require(re.fullmatch(r"spider \d+\.\d+\.\d+", env["spider"]), "invalid Spider version")
    require(re.fullmatch(r"3\.12\.\d+", env["python"]) and env["platform"], "wrong runtime")
    for name in ("binary_sha256", "client_sha256"):
        require(re.fullmatch("[0-9a-f]{64}", env[name]), "bad executable or client hash")
    require(canonical(report["summary"]) == canonical(summarize(report, smoke)), "wrong summary")


def check_reader(report, prose, all_known=False):
    require(all_known == report["environment"].get("all_known", False), "use the recorded --all-known setting")
    require(prose == report["environment"].get("prose", False), "use the recorded --prose setting")


def read(path, smoke):
    report = json.loads(path.read_bytes(), object_pairs_hook=unique)
    verify(report, smoke)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", required=True, type=Path)
    cli.add_argument("--smoke", action="store_true")
    cli.add_argument("--prose", action="store_true")
    cli.add_argument("--all-known", action="store_true")
    args = cli.parse_args()
    report = read(args.verify, args.smoke)
    check_reader(report, args.prose, args.all_known)
    print(json.dumps(report["summary"], indent=2))
