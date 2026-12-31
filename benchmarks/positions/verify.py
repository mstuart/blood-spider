"""Recompute the lxml references, counts and ordering of the release report."""

from collections import Counter
import json
import re
import sys
from pathlib import Path
from hashlib import sha256

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import HERE, PAGES, SOURCE, cases, html


def verify(report):
    assert report["fixture"] == sha256(SOURCE.read_bytes()).hexdigest()
    assert report["pages"] == len(PAGES) == 2
    expressions = list(cases["expressions"]())
    assert len(expressions) == len(set(expressions)) == 47
    roots = [html.fromstring(page) for page in PAGES]
    for name, version, supported in (("before", "0.19.0", 18), ("after", "0.20.0", 94)):
        data = report[name]
        assert data["version"] == f"spider {version}"
        assert re.fullmatch("[0-9a-f]{64}", data["sha256"])
        totals = Counter(match=0, wrong=0, unsupported=0)
        for row, query in zip(data["rows"], expressions, strict=True):
            reference = [root.xpath(query) for root in roots]
            assert query == row["query"] and row["expected"] == reference
            for actual, expected in zip(row["actual"], reference, strict=True):
                if actual is None:
                    totals["unsupported"] += 1
                else:
                    totals["match" if actual == expected else "wrong"] += 1
        assert dict(totals) == data["counts"] == dict(match=supported, wrong=0, unsupported=94-supported)


if __name__ == "__main__":
    verify(json.loads((HERE / "results.json").read_bytes()))
    print("Verified both native result sets against lxml")
