"""Check archived benchmark reports offline, without executing a benchmark or a client."""

import argparse
import hashlib
import json
import re
from collections import defaultdict
from itertools import product
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
SCHEMES = {"http", "https"}
BUILDS = {"old", "current"}
PEER = "aiohttp-lxml"
CORPUS = "1c9eaf0c973023f69edb851f5a800e35ae4c79451bca32289f1282b4dcd66ca6"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "duplicate JSON field")
    return result


def load(path):
    def invalid(value):
        raise ValueError(f"invalid numeric literal {value}")

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object, parse_constant=invalid)


def positive(record, *keys):
    for key in keys:
        check(type(record[key]) is int and record[key] > 0, f"invalid {key}")


def digest(value):
    check(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value), "invalid SHA-256 digest")


def matrix(report, axes, cases):
    """Require exactly one trial for each case and round, regardless of execution order."""
    positive(report, "rounds")
    rounds = report["rounds"]
    check(3 <= rounds <= 20, "expected 3–20 rounds")
    remaining = set(product(cases, range(1, rounds + 1)))
    grouped = defaultdict(list)
    for row in report["trials"]:
        positive(row, "round")
        case = tuple(row[key] for key in axes)
        slot = case, row["round"]
        check(slot in remaining, f"unexpected or repeated trial {slot}")
        remaining.remove(slot)
        grouped[case].append(row)
    check(not remaining, f"missing {len(remaining)} trial(s)")
    return grouped


def field(report):
    workers = {"spider", "baseline", "scrapling", "lxml", "scrapy", "selectolax",
               "cheerio", "goquery", "colly", "rust"}
    check(report["system"] and report["input_sha256"] == CORPUS, "wrong 10,000-page corpus")
    check(report["samples"].keys() == workers, "incomplete worker list")
    rounds = len(report["samples"]["spider"])
    check(rounds >= 3, "insufficient field trials")
    summary = {}
    for worker, samples in report["samples"].items():
        check(len(samples) == rounds, f"missing trials for {worker}")
        errors = samples[0]["mismatches"]
        check(isinstance(errors, list) and len(errors) <= 10_000 and
              all(isinstance(name, str) and name for name in errors) and
              len(set(errors)) == len(errors), f"invalid mismatches for {worker}")
        for sample in samples:
            positive(sample, "ns", "peak_kib")
            check(sample["mismatches"] == errors, f"inconsistent answers from {worker}")
            check(sample["exit"] in (0, 1) and (sample["exit"] == 0 or errors), f"invalid exit for {worker}")
        summary[worker] = {
            "exact": 10_000 - len(errors),
            "median_ms": round(median(r["ns"] for r in samples) / 1e6, 3),
            "max_kib": max(r["peak_kib"] for r in samples),
        }
    check(not report["samples"]["spider"][0]["mismatches"], "Spider failed the corpus check")
    check(report["summary"] == summary, "field summary differs from samples")


def million(report):
    positive(report, "enqueue_ns", "status_ns", "three_claims_ns", "peak_kib", "bytes")
    count = report["unique"]
    check(count == 1_000_000 and report["submitted"] == count + count // 10, "wrong queue input counts")
    check(report["status"] == {"pending": count, "failed": 0, "leased": 0, "succeeded": 0},
          "unexpected queue status after deduplication")
    check(report["leased"] == 3 * 16, "incomplete claims")
    check(report["unique_per_second"] == round(count * 1e9 / report["enqueue_ns"], 2), "incorrect enqueue rate")


def browser(report):
    dependencies = load(HERE.parent / "browser" / "package.json")["dependencies"]
    check(report["dependencies"] == dependencies and report["chromium"] and report["node"],
          "missing or inconsistent browser versions")
    engines = {"auto", "browser", "pool-auto", "pool-browser", "playwright", "crawlee"}
    cases = set(product({"static", "mixed"}, engines)) | {("static", "http")}
    for (workload, engine), rows in matrix(report, ("workload", "engine"), cases).items():
        automatic = engine in ("auto", "pool-auto", "http")
        rendered = (2 if workload == "mixed" else 0) if automatic else 6
        documents = 6 + (rendered if automatic else 0)
        launches = 0 if not rendered else 2 if engine in ("auto", "browser") else 1
        for row in rows:
            positive(row, "elapsedMs")
            check((row["verified"], row["documents"], row["browserPages"]) == (6, documents, rendered),
                  f"{workload}/{engine} has wrong output, document or rendering counts")
            if engine == "crawlee":  # The external pool can replace a process.
                check(1 <= row["launches"] <= rendered, "invalid Crawlee launch count")
            else:
                check(row["launches"] == launches, f"wrong launch count for {workload}/{engine}")


def transfer(row, requests, jobs, memory_key):
    positive(row, "elapsed_ns", "connections", "peak_origin_requests", "output_bytes")
    check(row["requests"] == requests and row["connections"] <= requests, "unexpected request count")
    check(row["peak_origin_requests"] <= min(jobs, row["connections"]), "invalid concurrency")
    digest(row["output_sha256"])
    for key in (memory_key, "combined_rss_kib"):
        if row[key] is not None:  # Sampling can miss a short process.
            positive(row, key)


def recovery(groups):
    check(groups.keys() == SCHEMES, "missing recovery transport")
    for scheme, results in groups.items():
        check(results.keys() == BUILDS, f"missing {scheme} recovery build")
        outputs = set()
        for entry in results.values():
            check(entry["committed"] == 16 and entry["interrupted_requests"] == entry["committed"] + 2,
                  "incorrect interruption point")
            check(entry["resumed_rows"] == 33 and entry["refetched_committed"] == entry["replay_requests"] == 0,
                  "incomplete recovery or unexpected refetch")
            row = entry["resume"]
            transfer(row, entry["resumed_rows"] - entry["committed"] + 1, 1, "spider_hwm_kib")
            outputs.add((row["output_sha256"], row["output_bytes"]))
        check(len(outputs) == 1, f"replayed {scheme} output changed between builds")


def network(report, peer=False):
    # Fixed inputs from network.fixture(1000). Timing and scores come from samples.
    pages, jobs = report["pages"], report["jobs"]
    check((pages, jobs, report["document_bytes"]) == (1000, 4, 8_041_810), "wrong loopback fixture")
    check(report["platform"] and report["tls"], "missing platform or TLS version")
    positive(report, "sample_ms", "service_ms")
    hashes = report["sha256" if peer else "binary_sha256"]
    for name in ("old", "current", "pool"):
        digest(hashes[name])
    check(hashes["old"] != hashes["current"], "identical baseline and candidate")
    check(report["versions"]["old"] == "spider 0.11.0", "unexpected baseline")
    engines = BUILDS | {PEER} if peer else BUILDS
    groups = matrix(report, ("scheme", "engine" if peer else "build"), product(SCHEMES, engines))
    memory = "main_hwm_kib" if peer else "spider_hwm_kib"
    metrics = ["elapsed_ns", "pages_per_second", "requests", "connections", "peak_origin_requests",
               memory, "combined_rss_kib"]
    if peer:
        client = (HERE / "peer_client.py").read_bytes().replace(b"\r\n", b"\n")
        check(hashes["peer_client"] == hashlib.sha256(client).hexdigest(), "peer client changed")
        check(all(report["versions"][key] for key in ("aiohttp", "lxml", "python")), "missing peer versions")
        metrics.extend(["arrival_span_ns", "arrival_intervals_per_second"])
    else:
        recovery(report["recovery"])
    summary = {}
    for scheme in SCHEMES:
        outputs, normalized = set(), set()
        for engine in engines:
            rows = groups[scheme, engine]
            for row in rows:
                transfer(row, pages + 1, jobs, memory)
                check(row["pages_per_second"] == round(pages * 1e9 / row["elapsed_ns"], 2), "wrong crawl rate")
                if engine != PEER:
                    outputs.add((row["output_sha256"], row["output_bytes"]))
                if peer:
                    positive(row, "arrival_span_ns")
                    span = row["arrival_span_ns"]
                    check(row["verified_rows"] == pages and span < row["elapsed_ns"], "invalid peer sample")
                    check(row["arrival_intervals_per_second"] == round(pages * 1e9 / span, 2), "wrong arrival rate")
                    digest(row["normalized_sha256"])
                    normalized.add(row["normalized_sha256"])
            summary[f"{scheme}-{engine}"] = {
                key: median(r[key] for r in rows) if all(r[key] is not None for r in rows) else None
                for key in metrics
            }
        check(len(outputs) == 1 and (not peer or len(normalized) == 1), f"{scheme} output mismatch")
    check(report["summary"] == summary, "network summary differs from trials")


def shared_queue(report):
    positive(report, "snapshots", "verified", "work_ns")
    check(len(report["workers"]) == len(report["origins"]) == 4, "wrong number of workers or origins")
    check(report["verified"] == sum(w["processed"] for w in report["workers"]) == 1000,
          "incomplete durable queue run")
    check(all(w["failed"] == 0 for w in report["workers"]), "failed worker task")
    for site in report["origins"]:
        positive(site, "peak", "policies")
        check(site["peak"] <= 4 and site["pages"] == 250, "wrong origin request count")
    check(report["pages_per_second"] == round(1000 * 1e9 / report["work_ns"], 2), "wrong durable queue rate")


def crawl4ai(report):
    cases = {("static", "crawl4ai"), ("mixed", "crawl4ai")}
    for (name, _), rows in matrix(report, ("workload", "engine"), cases).items():
        for row in rows:
            positive(row, "elapsedMs")
            check((row["documents"], row["launches"], row["browserPages"], row["verified"]) == (6, 1, 6, 6),
                  "wrong Crawl4AI document, launch or heading count")
            paths = [f["path"] for f in row["failures"]]
            check(len(paths) == len(set(paths)) == 6 - row["successfulPages"], "wrong success count")
            expected = {f"/{'dynamic' if name == 'mixed' and i in (2, 5) else 'static'}/{i}" for i in range(6)}
            check(set(paths) <= expected, "unknown fixture in failure report")


def verify(directory):
    reports = {}
    for name, validator in (("field", field), ("million", million), ("network", network),
                            ("peer", lambda data: network(data, peer=True)), ("browser", browser),
                            ("repeat-peer", lambda data: network(data, peer=True)),
                            ("work", shared_queue), ("crawl4ai", crawl4ai)):
        try:
            reports[name] = load(directory / f"{name}.json")
            validator(reports[name])
        except (KeyError, TypeError, ValueError, IndexError) as error:
            raise ValueError(f"{name}.json: {error}") from error
    current = reports["field"]
    digest(current["binary"])
    check(current["binary"] == reports["work"]["binary"], "queue binary changed")
    check(current["binary"] == load(directory / "languages.json")["runs"]["native"]["sha256"],
          "article binary changed")
    check(reports["browser"]["chromium"] == reports["crawl4ai"]["chromium"], "browser changed")
    check((reports["peer"]["rounds"], reports["repeat-peer"]["rounds"]) == (3, 9), "wrong peer rounds")
    for field_name in ("sha256", "versions", "service_ms", "sample_ms"):
        check(reports["peer"][field_name] == reports["repeat-peer"][field_name], "client setup changed")
    check(re.fullmatch(r"spider \d+\.\d+\.\d+", current["version"]), "invalid current version")
    for key in ("version", "binary"):
        check(reports["million"][key] == current[key], f"frontier {key} changed")
    for key in ("network", "peer"):
        check(reports[key]["versions"]["current"] == current["version"], f"{key} version changed")
    for key, value in reports["network"]["binary_sha256"].items():
        check(reports["peer"]["sha256"][key] == value, f"{key} binary changed between crawl suites")
    check(reports["network"]["binary_sha256"]["current"] == current["binary"], "current binary changed")
    for key in ("service_ms", "sample_ms"):
        check(reports["network"][key] == reports["peer"][key], f"{key} changed between crawl suites")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=HERE / "results")
    try:
        verify(parser.parse_args().directory)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(1, f"Invalid benchmark archive. {exc}\n")
    print("Verified field, frontier, loopback, peer and browser benchmark reports")
