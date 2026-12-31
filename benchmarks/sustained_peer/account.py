"""Partition request time on the mixed fixture using the server's overlap histogram."""

import argparse
import json
import sys
from math import isclose
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_peer as peer


def account(row, jobs):
    """Return additive milliseconds. No component isolates a client's own cost."""
    bins = row["service_ns"]
    if len(bins) != jobs + 1 or any(type(ns) is not int or ns < 0 for ns in bins):
        raise ValueError("invalid overlap histogram")
    active = row["ms"] - row["robots_ns"] / 1e6
    outside = active - sum(bins) / 1e6
    if outside < 0:
        raise ValueError("handler interval exceeded active time")
    # During a bin with n sleeping handlers, n/jobs is accounted for by
    # observed handler work. Charge the remainder to unused service capacity.
    work = sum(i * ns for i, ns in enumerate(bins)) / (1e6 * jobs)
    partial = sum((jobs - i) * bins[i] for i in range(1, jobs)) / (1e6 * jobs)
    gaps = bins[0] / 1e6
    if not isclose(work + partial + gaps + outside, active, abs_tol=1e-8):
        raise ValueError("time accounting mismatch")
    return dict(active=active, work=work, partial=partial, gaps=gaps, outside=outside)


def throughput(group, profile, scheme, jobs):
    stats = group["summary"]
    rates = [stats["timing_" + c]["pps"] for c in peer.CASES]
    memory = [stats["memory_" + c]["tree_pss_kib"] / 1024 for c in peer.CASES]
    total = stats["spider_over_peer_pps"]
    active = stats["spider_over_peer_active_pps"]
    return (
        f"| {profile.title()} | {scheme.upper()} | {jobs} | {rates[0]:,.0f} | {rates[1]:,.0f} | "
        f"{total['median']:.2f} | {active['median']:.2f} | {total['faster']}/6 | "
        f"{memory[0]:.2f} | {memory[1]:.2f} |"
    )


def rates(data):
    return "\n".join(throughput(data["groups"][peer.key(*g)], *g) for g in peer.GROUPS)


def report(data):
    peer.verify(data)
    rows = []
    for profile, scheme, jobs in peer.GROUPS:
        if profile != "mixed":
            continue
        group = data["groups"][peer.key(profile, scheme, jobs)]
        for name in peer.CASES:
            values = [account(row, jobs) for row in group["rows"]
                      if row["case"] == name and row["block"] == "timing"]
            if len(values) != peer.ROUNDS["timing"]:
                raise ValueError("missing timing run")
            averages = [mean(r[field] for r in values)
                        for field in ("active", "work", "partial", "gaps", "outside")]
            case = "Spider" if name == "spider" else "aiohttp"
            cells = " | ".join(f"{v:.1f}" for v in averages)
            rows.append(f"| {scheme.upper()} × {jobs} | {case} | {cells} |")
    return "\n".join(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", type=Path, help="check the table in a Markdown file")
    args = parser.parse_args()
    data = json.loads(args.report.read_bytes())
    timing = report(data)
    speed = rates(data)
    if args.check:
        doc = args.check.read_text(encoding="utf-8")
        if timing not in doc or speed not in doc:
            parser.error("timing or throughput table changed")
    print(speed)
    print(timing)
