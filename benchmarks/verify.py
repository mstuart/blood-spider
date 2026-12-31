"""Validate checked-in fixtures and summaries using just Python's standard library."""
import hashlib
import json
import math
from statistics import median

import departures
import spiders
from crawl import PAGES, SIZE, TRIALS
from run import BATCHES, HERE, SAMPLES, WARMUP, fixture


def verify_suite(folder):
    results = json.loads((folder / "results.json").read_text())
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
    crawl = json.loads((folder / "crawl-results.json").read_text())
    assert (crawl["requests"], crawl["pages"], crawl["values"]) == (PAGES + 2, PAGES, PAGES * SIZE)
    assert crawl["trials"] == TRIALS
    clients = {"Blood Spider CLI", "urllib + Scrapling", "fetch + Cheerio", "net/http + goquery"}
    assert crawl["cold_ns"].keys() == crawl["median_ms"].keys() == clients
    for name, samples in crawl["cold_ns"].items():
        assert len(samples) == crawl["trials"] and min(samples) > 0
        assert round(median(samples) / 1e6, 3) == crawl["median_ms"][name]


def verify_departures():
    data = json.loads((HERE / "departures.json").read_text())
    source = (HERE / "departures.py").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(source).hexdigest() == data["fixture_sha256"]
    archived = {f"spider 0.{i}.0" for i in range(3, 11)} | {"spider 0.10.1"}
    assert archived <= set(data["runs"])
    package = (HERE.parent / "package.blood").read_text()
    current = next(line.split('"')[1] for line in package.splitlines() if line.strip().startswith("version:"))
    assert "spider " + current in data["runs"], f"Run benchmarks/departures.py with Spider {current}"
    cases = [(name, expected) for name, expected, _ in departures.CASES]
    for runs in data["runs"].values():
        assert [(row["witness"], row["threshold"]) for row in runs] == [
            (False, None), (False, 75), (True, None), (True, 75)
        ]
        for row in runs:
            assert row["controls"] == len(cases)
            assert [(name, expected) for name, expected, _, _ in row["cases"]] == cases
            counts = dict(correct=0, wrong=0, withheld=0, rejected=0)
            for _, expected, value, outcome in row["cases"]:
                if value is None:
                    assert outcome == ("rejected" if expected is None else "withheld")
                else:
                    assert outcome == ("correct" if type(value) is int and value == expected else "wrong")
                counts[outcome] += 1
            assert counts == row["counts"]


def main():
    verify_suite(HERE)
    baselines = HERE / "baselines"
    for release in ("v0.1.0", "v0.2.0", "v0.3.0"):
        verify_suite(baselines / release)
    spiders.verify(json.loads((baselines / "v0.3.0/spiders.json").read_text()), archived=True)
    verify_departures()
    print("Verified selector and loopback crawl results, the 0.3.0 spider archive, and departure scores")


if __name__ == "__main__":
    main()
