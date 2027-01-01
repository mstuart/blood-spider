"""Offline technical pilot scores. Only counts, statuses and digests leave score_page."""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from webmain.run import counts, digest, f1, require, tokens

READERS = ("spider", "trafilatura", "readability")
STATUSES = ("ok", "empty", "error", "timeout", "rejected")
METRICS = ("f1", "four")


def score_page(reference: str, outputs: dict[str, tuple[str, str]]) -> dict:
    require(isinstance(reference, str), "invalid reference")
    require(isinstance(outputs, dict) and outputs.keys() == set(READERS), "wrong readers")
    gold = tokens(reference)
    scores = {"words": len(gold), "reference_sha256": digest(reference)}
    for name in READERS:
        pair = outputs[name]
        require(isinstance(pair, tuple) and len(pair) == 2, "invalid reader result")
        status, text = pair
        require(status in STATUSES and isinstance(text, str), "invalid status or text")
        require(text.strip() if status == "ok" else text == "", "text contradicts status")
        scores[name] = counts(gold, text, status)
    return scores


def sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)


def page_metrics(scores):
    require(isinstance(scores, dict) and scores.keys() == {"words", "reference_sha256", *READERS},
            "wrong score fields")
    size, reference = scores["words"], scores["reference_sha256"]
    require(type(size) is int and 36 <= size <= sys.maxsize, "invalid reference length")
    require(sha(reference) and reference != digest(""), "invalid reference digest")
    # Identical bytes on the same page must give identical token and overlap counts.
    seen = {reference: [size, size, size - 3]}
    page = {}
    for name in READERS:
        row = scores[name]
        require(isinstance(row, list) and len(row) == 5, "invalid reader row")
        length, hit, quad, status, output = row
        require(all(type(n) is int and 0 <= n <= sys.maxsize for n in row[:3]), "invalid count")
        require(hit <= min(length, size) and quad <= max(0, hit - 3), "impossible overlap")
        require(status in STATUSES and sha(output), "invalid status or digest")
        if status == "ok":
            require(output != digest(""), "missing output")
        else:
            require(length == 0 and output == digest(""), "nonempty failure")
        require(seen.setdefault(output, row[:3]) == row[:3], "inconsistent output counts")
        page[name] = {
            "f1": f1(row, size, 1),
            "four": f1(row, size, 4),
            "coverage": float(length > 0),
            "status": status,
        }
    return page


def contrast(points, other, metric):
    diffs = [p["spider"][metric] - p[other][metric] for p in points]
    return {
        "wins": sum(d > 0 for d in diffs),
        "losses": sum(d < 0 for d in diffs),
        "ties": diffs.count(0),
        "difference": mean(diffs),
    }


def aggregate(points, *, by_site=False):
    readers = {}
    for name in READERS:
        readers[name] = {k: mean(p[name][k] for p in points) for k in (*METRICS, "coverage")}
        if not by_site:
            statuses = Counter(p[name]["status"] for p in points)
            readers[name]["statuses"] = {s: statuses[s] for s in STATUSES}
    paired = {
        "spider_minus_" + other: {m: contrast(points, other, m) for m in METRICS}
        for other in READERS[1:]
    }
    return {"count": len(points), "readers": readers, "paired": paired}


def summarize(rows):
    """Coverage is the fraction with tokens. In site_mean each site gets one vote."""
    require(isinstance(rows, list) and rows, "no measured pages")
    seen, groups = set(), defaultdict(list)
    for row in rows:
        require(isinstance(row, dict) and row.keys() == {"id", "site", "scores"}, "wrong page fields")
        key, site = row["id"], row["site"]
        require(sha(key) and key not in seen, "invalid or duplicate page")
        require(isinstance(site, str) and site.strip() == site and site, "invalid site")
        seen.add(key)
        groups[site].append(page_metrics(row["scores"]))
    sites = {site: aggregate(groups[site]) for site in sorted(groups)}
    return {
        "sites": sites,
        "pages": aggregate([p for group in groups.values() for p in group]),
        "site_mean": aggregate([s["readers"] for s in sites.values()], by_site=True),
    }


def verify(rows, summary):
    # Compare JSON so true, 1 and 1.0 cannot impersonate each other.
    expected = json.dumps(summarize(rows), sort_keys=True)
    require(json.dumps(summary, sort_keys=True, allow_nan=False) == expected, "summary drift")
