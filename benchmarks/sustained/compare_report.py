"""Check the published 0.33 medians, paired counts and executable identities."""

import json
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROLLING = HERE.parent / "rolling_buffer"
WINDOWS = ("baseline", "owned", "peer")
SCHEDULES = ("before_rolling", "after_rolling", "after_fixed")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def line(*fields):
    return "| " + " | ".join(str(v) for v in fields) + " |"


def windows(data, repeat):
    blocks = ("repeat",) if repeat else ("forward", "reverse")
    cases = WINDOWS[:2] if repeat else WINDOWS
    for size in ("small", "medium", "large", "sustained"):
        if repeat and size == "small":
            continue
        for scheme in ("http", "https"):
            rows = [row for b in blocks for row in data[b][size][scheme]["rows"]]
            values = []
            for key in ("ms", "rss_kib"):
                for mode in cases:
                    samples = [r[key] for r in rows if r["case"] == mode]
                    require(len(samples) == (12 if repeat else 6), "unexpected sample count")
                    values.append(f"{median(samples):,.2f}".removesuffix(".00"))
            yield line(data["forward"][size]["count"], scheme.upper(), *values,
                       sum(row["quota_hits"] for row in rows))


def active(data):
    for size in ("small", "medium", "large", "sustained"):
        for scheme in ("http", "https"):
            rows = [row for b in ("forward", "reverse") for row in data[b][size][scheme]["rows"]]
            values = (median(r["active_ms"] for r in rows if r["case"] == mode) for mode in WINDOWS)
            yield line(data["forward"][size]["count"], scheme.upper(), *(f"{v:,.2f}" for v in values))


def rolling(data):
    for number, name in enumerate(("refill", "repeat", "third"), 1):
        report = json.loads((ROLLING / f"{name}.json").read_bytes())
        require(report["versions"] == {"before": "spider 0.32.0", "after": "spider 0.33.0"},
                "wrong versions")
        for build, case in (("before", "baseline"), ("after", "owned")):
            require(report["binaries"][build] == data["sha256"][case], "different executables")
        for group, label in (("small", "8 kB"), ("medium", "512 kB")):
            rows = report["groups"][group]["rows"]
            times = {(r["round"], r["case"]): r["elapsed_ns"] for r in rows}
            require(len(times) == len(rows) == 36, "missing trial or duplicate round")
            faster = [sum(times[i, "after_rolling"] < times[i, mode] for i in range(12))
                      for mode in ("before_rolling", "after_fixed")]
            elapsed = [round(median(times[i, mode] for i in range(12)) / 1e6, 3)
                       for mode in SCHEDULES]
            peak = [median(r["maxrss_kib"] for r in rows if r["case"] == mode)
                    for mode in SCHEDULES]
            yield line(number, label, *(f"{v:,}" for v in elapsed), *(f"{n}/12" for n in faster),
                       *(f"{v:,}" for v in peak), sum(r["quota_hits"] for r in rows))


def main():
    data = json.loads((HERE / "compare-0.33.0.json").read_bytes())
    expected = [*windows(data, False), *windows(data, True), *active(data), *rolling(data)]
    report = (HERE / "COMPARE.md").read_text(encoding="utf-8")
    actual = [s for s in report.splitlines() if s.startswith("| ") and s[2:3].isdigit()]
    require(actual == expected, "reported rows differ from the archived trials")
    print("Matched all 28 rows across 504 crawls on the same two builds")


if __name__ == "__main__":
    main()
