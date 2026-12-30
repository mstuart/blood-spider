"""Validate checked-in fixtures and summaries using just Python's standard library."""
import hashlib
import json
import math
from statistics import median

from run import BATCHES, HERE, SAMPLES, WARMUP, fixture


def main():
    results = json.loads((HERE / "results.json").read_text())
    assert (results["warmup"], results["batches"], results["samples"]) == (WARMUP, BATCHES, SAMPLES)
    cases = {(30, "text"), (1000, "text"), (1000, "href")}
    engines = {"Blood Spider", "Scrapling", "Beautiful Soup", "lxml", "Cheerio", "goquery"}
    expected = {(size, mode, name) for size, mode in cases for name in engines}
    for row in results["results"]:
        expected.remove((row["size"], row["mode"], row["name"]))
        raw, _ = fixture(row["size"], row["mode"])
        assert (row["sha256"], row["bytes"]) == (hashlib.sha256(raw).hexdigest(), len(raw))
        warm = sorted(row["warm_ns"])
        assert len(warm) == BATCHES * SAMPLES and min(warm) > 0
        assert round(median(warm) / 1e6, 4) == row["median_ms"]
        assert round(warm[math.ceil(len(warm) * 0.95) - 1] / 1e6, 4) == row["p95_ms"]
        cold = row["cold_ns"]
        if row["size"] == 30:
            assert len(cold) == BATCHES and min(cold) > 0
            assert round(median(cold) / 1e6, 4) == row["cold_median_ms"]
        else:
            assert cold == []
    assert not expected
    crawl = json.loads((HERE / "crawl-results.json").read_text())
    assert (crawl["requests"], crawl["pages"], crawl["values"]) == (26, 24, 720)
    assert crawl["cold_ns"].keys() == crawl["median_ms"].keys() and len(crawl["cold_ns"]) == 4
    for name, samples in crawl["cold_ns"].items():
        assert len(samples) == crawl["trials"] and min(samples) > 0
        assert round(median(samples) / 1e6, 3) == crawl["median_ms"][name]
    print("Verified 18 selector workloads and four loopback crawl summaries")


if __name__ == "__main__":
    main()
