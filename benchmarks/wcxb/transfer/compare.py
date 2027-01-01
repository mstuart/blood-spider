"""Freeze, measure, verify, or replay the WCXB test-site transfer comparison."""

import argparse
import json
import os
import platform
import re
import signal
import subprocess
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from wcxb.mixed_sites import compare as mixed
from wcxb.transfer import inventory
from webmain.run import digest, require, tokens

BINARY = "1630050141f83a7692a98dd6d0dc2ff439eafc58089e4babc55d5777d8f691ca"
SPIDER = "spider 0.67.0"
MIN_SITES = 10
TYPES = {"documentation", "forum", "product", "service"}
INDEX = "f01ae8e0cf7d7a97f8a05e2a6c6416c56fcd758e5686bf932f1e59f3b3acdba5"
EXTERNAL = dict(earlier=1333, dragnet=500, dev=1497, test=363, webmain=545,
                daniel=1689, regions=7809, publishers=424, ispras=722, technical=46)
COLUMNS = ["site_sha256", "raw_sha256", "label_sha256", "text_sha256",
           "words_sha256", "tokens", "page_type", "bytes"]
commitment = mixed.ex.commitment


def protocol(path):
    plan = mixed.protocol(path)
    plan.update(spider=SPIDER, binary_sha256=BINARY, minimum_sites_for_interval=MIN_SITES,
                page_types=sorted(TYPES), timeout_seconds=mixed.ex.TIMEOUT, split="test",
                screen_helpers=inventory.HELPER_PIN)
    for name in ("compare.py", *inventory.audit_files()):
        plan["sources"]["wcxb/transfer/" + name] = digest((HERE / name).read_bytes())
    return plan


def manifest(data):
    require(data["revision"] == inventory.REV and data["index"] == INDEX and data["split"] == "test"
            and data["tree_commitments"] == inventory.PINS and data["columns"] == COLUMNS,
            "wrong candidate pool")
    require(data["external"] == EXTERNAL and data["external_records"] == sum(EXTERNAL.values())
            and data["l3s_gn1_checked"] is False, "wrong prior inventory")
    require(data["files"] == inventory.audit_files()
            and inventory.helper_hash() == data["helpers"] == inventory.HELPER_PIN, "screen drift")
    kept, excluded = data["retained"], data["excluded"]
    keys = kept.keys() | excluded.keys()
    require(kept, "empty selection, stop without running readers")
    require(len(keys) == data["candidates"] == 148 and kept.keys().isdisjoint(excluded)
            and commitment(sorted(keys)) == inventory.PINS["ids"] and commitment(kept) == data["commitment"],
            "incomplete or changed membership")
    for row in kept.values():
        require(len(row) == 8 and all(mixed.ex.SHA.fullmatch(v) for v in row[:5])
                and type(row[5]) is int and row[5] >= 36 and type(row[7]) is int and 0 < row[7] <= mixed.FRAME,
                "invalid membership row")
    for i in (1, 2, 4):
        require(len({r[i] for r in kept.values()}) == len(kept), "duplicate input or reference")
    kinds = Counter(r[6] for r in kept.values())
    candidates = data["candidate_types"]
    require(data["sites"] == len({r[0] for r in kept.values()}) and kinds == data["retained_types"]
            and all(re.fullmatch("[a-zA-Z0-9_-]+", k) and k not in ("article", "listing", "collection")
                    and type(n) is int and n > 0 for k, n in candidates.items())
            and sum(candidates.values()) == 148 and kinds <= Counter(candidates), "invalid site or type counts")
    require(all(flags and flags == sorted(set(flags)) for flags in excluded.values())
            and Counter(f for flags in excluded.values() for f in flags) == data["reasons"], "exclusion drift")
    return kept


def inputs(repo, cohort):
    from wcxb.transfer import screen

    inventory.inventory(repo)
    metadata = {k: {"page_type": v[6]} for k, v in cohort.items()}
    for key, kind, url, text, raw, label in screen.pages(repo, metadata):
        words = tokens(text)
        site = digest(screen.history.audit.site(urlsplit(url).hostname) or "")
        require(cohort[key] == screen.mixed.row(site, kind, text, raw, label, words), "test input drift")
        yield key, raw.decode(), words


def observe(workers, requests, refs, md):
    rows, passes = {}, []
    for i, (order, pair) in enumerate(mixed.schedule(sorted(requests))):
        observations = []
        for name in pair:
            proc = workers[name]
            ns, kib, out = mixed.run_pass(proc, order, requests)
            if not i:
                proc.expected_exit = int(name == "spider" and any(s != "ok" for s, _ in out.values()))
                rows[name] = {k: mixed.counts(refs[k], text, status, md if text else None)
                              for k, (status, text) in out.items()}
            stamps = {k: [status, digest(text)] for k, (status, text) in out.items()}
            require(stamps == {k: r[3:] for k, r in rows[name].items()}, "reader output drift")
            observations.append([name, ns if i else None, kib, mixed.commitment(order, stamps)])
            del out
            print(f"Completed pass {i} for {name}", file=sys.stderr, flush=True)
        passes.append(observations)
    return rows, passes


def measure(binary, repo, cohort, plan):
    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    require(platform.python_version() == plan["python"], "wrong Python")
    for package, pin in mixed.PACKAGES.items():
        require(version(package) == pin, f"expected {package}=={pin}")
    require(subprocess.check_output([binary, "--version"], text=True, timeout=10).strip() == SPIDER,
            "wrong Spider release")
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    requests, refs = mixed.frames(inputs(repo, cohort), cohort)
    md = mixed.engine()
    previous = signal.signal(signal.SIGALRM, mixed.eff.expired)
    try:
        with (mixed.eff.worker([binary, *mixed.FLAGS]) as spider,
              mixed.eff.worker([sys.executable, "-IB", mixed.__file__, "--peer"]) as peer):
            rows, passes = observe(dict(spider=spider, trafilatura=peer), requests, refs, md)
    finally:
        signal.signal(signal.SIGALRM, previous)
    require(digest(binary.read_bytes()) == BINARY, "binary changed")
    return dict(platform=platform.platform(), cpus=sorted(os.sched_getaffinity(0)), rows=rows, passes=passes)


def summarize(report, cohort, sha, candidates):
    require(cohort, "empty cohort")
    summary = mixed.summarize(report, cohort, sha)
    if summary["sites"] < MIN_SITES:
        summary["word"]["site_interval_95"] = None
    summary["absent_page_types"] = sorted((TYPES | set(candidates)) - summary["by_page_type"].keys())
    return summary


def verify(saved, cohort, sha, candidates):
    report = saved.copy()
    expected = report.pop("summary")
    result = summarize(report, cohort, sha, candidates)
    require(commitment(result) == commitment(expected), "summary drift")
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group(required=True)
    for name in ("freeze", "measure", "verify", "replay"):
        modes.add_argument("--" + name, type=Path)
    cli.add_argument("--manifest", type=Path, required=True)
    for name in ("plan", "wcxb", "spider"):
        cli.add_argument("--" + name, type=Path)
    args = cli.parse_args()
    if (bool(args.plan) == bool(args.freeze) or bool(args.verify) == bool(args.spider)
            or bool(args.measure or args.replay) != bool(args.wcxb)):
        cli.error("supply --plan except for freeze, --spider except for verify, --wcxb for measure or replay")
    if args.measure and args.measure.exists():
        cli.error("choose a new output path")
    plan = protocol(args.manifest)
    data = mixed.read(args.manifest)
    cohort = manifest(data)
    if args.spider:
        require(digest(args.spider.read_bytes()) == BINARY, "wrong executable digest")
    if args.freeze:
        mixed.save(args.freeze, plan)
        print(digest(args.freeze.read_bytes()))
        return
    require(commitment(mixed.read(args.plan)) == commitment(plan), "plan or files changed")
    sha = digest(args.plan.read_bytes())
    if args.verify or args.replay:
        saved = mixed.read(args.verify or args.replay)
        summary = verify(saved, cohort, sha, data["candidate_types"])
        if args.verify:
            print(json.dumps(summary, indent=2))
            return
    report = measure(args.spider.resolve(strict=True), args.wcxb, cohort, plan)
    report["freeze_sha256"] = sha
    require(protocol(args.manifest) == plan and digest(args.plan.read_bytes()) == sha, "plan changed")
    summary = summarize(report, cohort, sha, data["candidate_types"])
    if args.replay:
        require(report["rows"] == saved["rows"], "replay changed scores, statuses, or output")
    else:
        mixed.save(args.measure, dict(report, summary=summary))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
