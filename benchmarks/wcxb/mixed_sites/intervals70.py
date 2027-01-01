"""Compare word and four-token F1 on the two archived 0.70 WCXB mixed groups.

Run from the repository root with Python 3.12. No inputs beyond the checkout.
"""

import json
import sys
from math import isclose
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path("benchmarks").resolve()))
from wcxb.mixed_sites import focus70
from webmain.run import digest, f1, require

c = focus70.c
BUILD = "7c93d5d1265981f6bae3432dda66d6689438f5e1a714ede3c1a781cfb41e66e9"
REPORT = "43ba72dc78f0cc50605a61d0cacaf748b49ffbf43264886151479f415083ac79"


def paired(cohort, left, right, n):
    """Each page gets one vote for wins. Each site gets one vote in the bootstrap."""
    require(n in (1, 4) and cohort.keys() == left.keys() == right.keys(), "incomplete pair")
    keys = sorted(cohort)

    def pages(rows):
        return {k: f1(rows[k], cohort[k][5], n) for k in keys}

    a, b = pages(left), pages(right)
    x, y = c.site_means(a, cohort), c.site_means(b, cohort)
    sites = {site: x[site] - y[site] for site in x}
    return dict(wins=sum(a[k] > b[k] for k in keys),
                losses=sum(a[k] < b[k] for k in keys),
                ties=sum(a[k] == b[k] for k in keys),
                site_difference=mean(sites.values()),
                page_difference=mean(a[k] - b[k] for k in keys),
                site_interval_95=c.interval(sites))


def baseline():
    path = Path(__file__).with_name("focus70.json")
    require(digest(path.read_bytes()) == REPORT, "unexpected 0.70 report")
    data = c.read(path)
    saved = data.pop("summary")
    sources = focus70.archive()
    summary = focus70.prev.summarize(data, focus70.identity(BUILD), sources)
    require(c.ex.commitment(summary) == c.ex.commitment(saved), "0.70 summary drift")
    return compare(data, sources, summary)


def compare(data, sources, summary):
    """Use the same pairing and validation for any verified follow-up report."""
    result = {}
    for group, (plan, rows) in sources.items():
        patch = data["groups"][group]["changes"]
        require(not patch["before"] and not patch["trafilatura"], "baseline changed")
        cohort = plan["retained"]
        left, right = rows["spider"] | patch["after"], rows["trafilatura"]
        expected = summary["groups"][group]
        metrics = {}
        for name, n in (("word", 1), ("four", 4)):
            item = paired(cohort, left, right, n)
            a, b = (expected["readers"][r][name] for r in ("after", "trafilatura"))
            for weight in ("site", "page"):
                difference = a[weight + "_f1"] - b[weight + "_f1"]
                require(isclose(item[weight + "_difference"], difference, abs_tol=1e-14),
                        "reader means disagree")
            if n == 1:
                word = expected["word"]["after_minus_trafilatura"]
                for field in ("wins", "losses", "ties", "site_interval_95"):
                    require(item[field] == word[field], "word comparison drift")
            metrics[name] = item
        result[group] = metrics
    return result


if __name__ == "__main__":
    print(json.dumps(baseline(), indent=2))
