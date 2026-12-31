"""Check the archived request window experiment or measure a new loopback run."""

import argparse
import json
import re
import sys
from hashlib import sha256
from itertools import permutations
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import driver as suite
from driver import require

ARCHIVE = HERE / "results.json"
PIN = "add529101ca2fc2a0b0a11f313cadc564530163a6fb451331c8bbdf8b37a21c5"


def verify_trial(row, profile, i, case):
    prefix = f"{profile} round {i} {case}"
    counters = ("round", "rows", "requests", "concurrency", "connections", "crossed")
    require(all(type(row[name]) is int for name in counters), f"{prefix} counters")
    require(row["case"] == case and row["round"] == i, f"{prefix} order")
    require(row["delay_ms"] == suite.delays(i, profile), f"{prefix} sleep schedule")
    require(
        row["rows"] == suite.CHILDREN + 1 and row["requests"] == suite.CHILDREN + 2,
        f"{prefix} count",
    )
    require(
        1 <= row["concurrency"] <= row["connections"] <= suite.JOBS,
        f"{prefix} connections",
    )
    require(
        re.fullmatch("[0-9a-f]{64}", row["output_sha256"]), f"{prefix} output digest"
    )
    require(
        row["quota_hits"] is None
        or (type(row["quota_hits"]) is int and row["quota_hits"] >= 0),
        f"{prefix} quota",
    )
    spans = row["spans_us"]
    require(
        len(spans) == suite.CHILDREN and min(a for a, _ in spans) == 0,
        f"{prefix} intervals",
    )
    for (a, b), delay in zip(spans, row["delay_ms"], strict=True):
        require(
            type(a) is int
            and type(b) is int
            and 0 <= a < b
            and b - a >= 1000 * delay - 1,
            f"{prefix} interval",
        )
    span = max(b for _, b in spans)
    busy = sum(b - a for a, b in spans)
    require(abs(span - row["service_span_ms"] * 1000) < 1.01, f"{prefix} span")
    require(
        abs(busy - row["service_total_ms"] * 1000) <= len(spans) + 1,
        f"{prefix} service",
    )
    require(
        0 < row["service_span_ms"] <= row["elapsed_ms"] < float("inf"),
        f"{prefix} elapsed",
    )
    require(
        abs(busy / (suite.JOBS * span) - row["busy_fraction"])
        < 0.00006 + len(spans) / span,
        f"{prefix} utilization",
    )
    require(
        max(sum(a <= t < b for a, b in spans) for t, _ in spans) <= row["concurrency"],
        f"{prefix} peak",
    )
    width = suite.WINDOW
    gaps = [
        min(a for a, _ in spans[j:]) - max(b for _, b in spans[:j])
        for j in range(width, len(spans), width)
    ]
    # Recording full timestamps to microseconds can turn a tiny overlap into a tie.
    require(
        sum(t < 0 for t in gaps) <= row["crossed"] <= sum(t <= 0 for t in gaps),
        f"{prefix} overlap",
    )


def verify(report, archived):
    require(
        report["smoke"] is False and report["jobs"] == suite.JOBS,
        "expected a measured run",
    )
    for key in ("spider", "python", "aiohttp", "lxml"):
        require(isinstance(report[key], str) and report[key], f"missing {key} version")
    hashes = report["sha256"]
    sources = suite.inputs()
    rolling = report.get("rolling", False)
    require(type(rolling) is bool, "invalid rolling setting")
    keys = {*sources, "spider", "runner"}
    if not rolling:
        keys.add("spider-pool")
    require(set(hashes) == keys, "invalid sources")
    require(
        all(re.fullmatch("[0-9a-f]{64}", v) for v in hashes.values()), "invalid digest"
    )
    if archived:
        # The archive digest pins both binary identities and the original test
        # server. Its source also contains unrelated, independently revised tests.
        sources.pop("server")
        sources["runner"] = HERE / "original.py.txt"
        require(
            report["spider"] == "spider 0.25.0" and "https_window" not in report,
            "wrong archive",
        )
        require(
            suite.hashes(sources).items() <= hashes.items(),
            "different archived driver, fixture or Python peer",
        )
        width = suite.WINDOW
        schemes = ["http", "https"]
    else:
        width = report["https_window"]
        require(type(width) is int and width in (16, 64), "invalid HTTPS window")
        if rolling:
            require(width == suite.WINDOW, "rolling comparison is HTTP only")
            schemes = ["http"]
        else:
            schemes = (
                ["http", "https"] if "http/uniform" in report["runs"] else ["https"]
            )
    groups = report["runs"]
    require(
        set(groups) == {f"{s}/{p}" for s in schemes for p in ("uniform", "sparse")},
        "wrong profile set",
    )
    fingerprint = suite.digest(suite.documents(suite.CHILDREN + 1, 0))
    for scheme in schemes:
        widths = suite.profiles(scheme, width, report.get("rolling", False))
        ordered = [
            (i, case) for i, order in enumerate(permutations(widths)) for case in order
        ]
        outputs = set()
        for profile in ("uniform", "sparse"):
            data = groups[f"{scheme}/{profile}"]
            require(data["fixture"] == fingerprint, "fixture changed")
            for row, (i, case) in zip(data["samples"], ordered, strict=True):
                verify_trial(row, profile, i, case)
                if case != "peer":
                    outputs.add(row["output_sha256"])
            require(
                data["summary"] == suite.summarize(data["samples"], widths),
                "summary drift",
            )
        require(len(outputs) == 1, f"{scheme} Spider output drift")
    return schemes, width


def show(path):
    raw = path.read_bytes()
    archived = sha256(raw).hexdigest() == PIN
    require(archived or path.resolve() != ARCHIVE, "archive changed")
    report = json.loads(raw)
    schemes, width = verify(report, archived)
    count = sum(len(group["samples"]) for group in report["runs"].values())
    print(
        "Verified",
        count,
        "crawls",
        report["spider"],
        "Python",
        report["python"],
        "aiohttp",
        report["aiohttp"],
        "lxml",
        report["lxml"],
    )
    print(
        "scheme/profile case       elapsed_ms  service_span_ms  busy_pct  crossings  quota_hits"
    )
    for scheme in schemes:
        widths = suite.profiles(scheme, width, report.get("rolling", False))
        reference, candidate, _ = widths
        gaps = {}
        for profile in ("uniform", "sparse"):
            label = f"{scheme}/{profile}"
            data = report["runs"][label]
            n = len(data["samples"]) // len(widths)
            for case in widths:
                rows = [r for r in data["samples"] if r["case"] == case]
                s = data["summary"][case]
                hits = [r["quota_hits"] for r in rows]
                print(
                    f"{label:14} {case:10} {s['elapsed_ms']:10.2f}  {s['service_span_ms']:15.2f}  "
                    f"{100 * s['busy_fraction']:8.2f}  {sum(r['crossed'] for r in rows):6}/{len(rows) * 3}  "
                    f"{sum(hits) if None not in hits else 'unknown'}"
                )
            pairs = {(r["round"], r["case"]): r for r in data["samples"]}
            for other in (reference, "peer"):
                for metric in ("elapsed_ms", "service_span_ms"):
                    ratios = [
                        pairs[i, candidate][metric] / pairs[i, other][metric]
                        for i in range(n)
                    ]
                    print(
                        f"  paired {candidate}/{other} {metric} median {median(ratios):.4f}, "
                        f"lower in {sum(r < 1 for r in ratios)}/{len(ratios)}"
                    )
            gaps[profile] = [
                pairs[i, candidate]["service_span_ms"]
                - pairs[i, "peer"]["service_span_ms"]
                for i in range(n)
            ]
        differences = [
            a - b for a, b in zip(gaps["sparse"], gaps["uniform"], strict=True)
        ]
        print(
            f"  additional service span gap, median {median(differences):.2f} ms, "
            f"positive in {sum(d > 0 for d in differences)}/{len(differences)}"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="FILE")
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--smoke", action="store_true")
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--pool", type=Path)
    parser.add_argument("--https-only", action="store_true")
    parser.add_argument(
        "--rolling",
        action="store_true",
        help="compare HTTP window 16 with and without --rolling on a compatible CLI",
    )
    parser.add_argument("--https-window", type=int, choices=(16, 64))
    args = parser.parse_args()
    if args.verify:
        if (
            args.spider
            or args.pool
            or args.https_only
            or args.https_window
            or args.rolling
        ):
            parser.error("--verify reads the archive without a client or a server")
        show(args.verify)
        return
    if args.rolling:
        if args.pool or args.https_only or args.https_window:
            parser.error("--rolling cannot be combined with HTTPS options")
        schemes, pool = ["http"], None
    else:
        schemes = ["https"] if args.https_only else ["http", "https"]
        pool = (args.pool or suite.ROOT / "spider-pool").resolve(strict=True)
    spider = (args.spider or suite.ROOT / "spider").resolve(strict=True)
    result = suite.measure(
        spider,
        pool,
        schemes,
        args.https_window or suite.WINDOW,
        args.smoke,
        args.rolling,
    )
    if not args.smoke:
        verify(result, False)
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
