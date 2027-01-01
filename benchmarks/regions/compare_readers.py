"""Compare two mixed-layout WebMainBench samples with site-clustered uncertainty.

The legacy JSON key "articles" identifies the prose reader on 388 pages.
The source has no article labels. "mixed" identifies the HTML-region sample."""

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from math import sqrt
from pathlib import Path
from statistics import mean, stdev

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compare_development as comparison
from webmain.run import f1, require


def paired(rows):
    """Mean of page F1s or of site means. Cluster the paired errors by site."""
    groups = defaultdict(list)
    for site, left, right in rows:
        groups[site].append(left - right)
    require(len(groups) > 1, "need at least two sites")
    n = len(rows)
    result = {"pages": n, "sites": len(groups)}
    changes = [a - b for _, a, b in rows]
    result.update(wins=sum(x > 0 for x in changes), losses=sum(x < 0 for x in changes),
                  ties=changes.count(0))
    for unit in ("page", "site"):
        def average(index):
            if unit == "page":
                return mean(r[index] for r in rows)
            return sum(r[index] / len(groups[r[0]]) for r in rows) / len(groups)

        left, right = average(1), average(2)
        gap = left - right
        # Ratio-of-totals linearization, with the small-sample cluster correction.
        errors = ([sum(value - gap for value in group) for group in groups.values()]
                  if unit == "page" else [mean(group) - gap for group in groups.values()])
        size = n if unit == "page" else len(groups)
        margin = 1.96 * stdev(errors) * sqrt(len(groups)) / size
        result[unit] = dict(spider=left, trafilatura=right, difference=gap,
                            approximate_95=[gap - margin, gap + margin])
    return result


def scores(pages):
    return {name: paired([(site, f1(left, size, width), f1(right, size, width))
                          for site, size, left, right in pages])
            for name, width in comparison.dev.METRICS.items()}


def compare(article_path, mixed_path):
    # Each suite imports its own development.py. Validate the article archive
    # in its own interpreter before joining the committed counts by ID.
    validator = HERE.parent / "reader_throughput" / "protocol.py"
    subprocess.run([sys.executable, "-IBS", validator, "--prose", "--all-known",
                    "--verify", article_path], stdout=subprocess.DEVNULL, check=True)
    article = json.loads(article_path.read_bytes())
    web = HERE.parent / "webmain"
    groups = json.loads((web / "manifest.json").read_bytes())["groups"]
    cohort = groups["development"] | groups["reserve"]
    previous = {}
    for source in ("results.json", "prospective-results.json"):
        previous.update(json.loads((web / source).read_bytes())["rows"])
    data, prior = comparison.dev.baseline()
    retained = data["retained"]
    info, mixed = comparison.load(mixed_path, prior, retained)
    require(article["environment"]["binary_sha256"] == info["binary_sha256"], "different executables")
    return {
        "binary_sha256": info["binary_sha256"],
        "articles": scores([(cohort[k][0], previous[k]["words"], row["spider"], row["trafilatura"])
                            for k, row in article["rows"].items()]),
        "mixed_mode": info.get("mode", "--main"),
        "mixed": scores([(retained[k][0], retained[k][5], mixed[k], row["trafilatura"])
                         for k, row in prior.items()]),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("articles", type=Path, metavar="PROSE_REPORT")
    cli.add_argument("mixed", type=Path)
    args = cli.parse_args()
    print(json.dumps(compare(args.articles, args.mixed), indent=2))
