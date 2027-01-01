"""WCXB page scores and paired summaries for plain text from local readers."""

import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wcxb.run import count
from webmain.run import counts, f1, tokens


def validate_reference(reference, kind):
    """Check a plain-text reference and return normalized tokens for mixed pages."""
    if not isinstance(reference, str):
        raise ValueError("reference must be text")
    if kind == "mixed":
        words = tokens(reference)
        if len(words) < 4:
            raise ValueError("mixed reference needs at least four tokens")
        return words
    if kind != "article":
        raise ValueError("unknown page kind")
    if not re.search(r"\w", reference):
        raise ValueError("article reference needs at least one word")


def article_f1(hit, extra, missed):
    return 2 * hit / (2 * hit + extra + missed) if hit else 0.0


def score(reference, prediction, status, kind="article"):
    words = validate_reference(reference, kind)
    if not isinstance(prediction, str) or status not in ("ok", "empty", "error"):
        raise ValueError("invalid reader result")
    if status != "ok":
        return dict(word=0.0, four=0.0, status=status)
    if kind == "article":
        row = count({"main_content": reference, "with": [], "without": []}, prediction, status)
        size = row[0] + row[1]
        word, four = article_f1(*row[:3]), article_f1(*row[3:6])
    else:
        row = counts(words, prediction, status)
        size = row[0]
        word, four = f1(row, len(words), 1), f1(row, len(words), 4)
    return dict(word=word, four=four, status="ok" if size else "empty")


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["kind"] not in ("article", "mixed"):
            raise ValueError("unknown page kind")
        groups[row["kind"]].append(row)

    result = {}
    for kind, pages in groups.items():
        sites = defaultdict(list)
        for page in pages:
            sites[page["site"]].append(page)
        # For mixed pages each site gets one vote. Pair counts always use pages.
        units = sites.values() if kind == "mixed" else [pages]
        summary = dict(pages=len(pages), sites=len(sites), paired={})
        for reader in ("spider", "trafilatura"):
            statuses = [page[reader]["status"] for page in pages]
            scores = dict(errors=statuses.count("error"), empty=statuses.count("empty"))
            for metric in ("word", "four"):
                scores[metric] = mean(mean(p[reader][metric] for p in unit) for unit in units)
            summary[reader] = scores
        for metric in ("word", "four"):
            deltas = [p["spider"][metric] - p["trafilatura"][metric] for p in pages]
            summary["paired"][metric] = dict(
                wins=sum(d > 0 for d in deltas), losses=sum(d < 0 for d in deltas), ties=deltas.count(0)
            )
        result[kind] = summary
    return result
