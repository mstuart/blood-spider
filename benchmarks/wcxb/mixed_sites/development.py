"""Development check on the known WCXB mixed sites. Verify offline with python3 -IBS."""

import argparse
import json
import os
import platform
import signal
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from wcxb.mixed_sites import compare as c
from webmain.run import digest, f1, require

FREEZE = "2175285ab3f242b5bfa7754e5cf40511881fe28787fa32d93dda0aa3cb3e2718"
FIRST = "e7900e42094cad5287d9ca1fb3e05afbecae7b7bef98d2d734c3c0fe3e37f70e"
CANDIDATE = "spider 0.67.0"


def baseline():
    plan, first = ((HERE / name).read_bytes() for name in ("freeze.json", "results.json"))
    require(digest(plan) == FREEZE and digest(first) == FIRST, "original comparison changed")
    manifest = HERE / "manifest.json"
    require(json.loads(plan) == c.protocol(manifest), "protocol, manifest or sources changed")
    data = c.read(manifest)
    archived = json.loads(first, object_pairs_hook=c.ex.unique)
    saved = archived.pop("summary")
    expected = c.summarize(archived, data["retained"], FREEZE)
    require(c.ex.commitment(saved) == c.ex.commitment(expected), "archived scores changed")
    return data, archived["rows"]


def identity(sha):
    require(c.ex.SHA.fullmatch(sha) and sha != c.BINARY, "invalid candidate digest")
    return dict(spider=CANDIDATE, binary_sha256=sha, script_sha256=digest(Path(__file__).read_bytes()),
                baseline_sha256=FIRST, baseline_freeze_sha256=FREEZE)


def differences(before, after, cohort, keys):
    changes = {}
    for metric, n in (("word", 1), ("four", 4)):
        old = {k: f1(before[k], cohort[k][5], n) for k in keys}
        delta = {k: f1(after[k], cohort[k][5], n) - old[k] for k in keys}
        changes[metric] = dict(baseline_site_f1=mean(c.site_means(old, cohort).values()),
                               baseline_page_f1=mean(old.values()),
                               site_difference=mean(c.site_means(delta, cohort).values()),
                               page_difference=mean(delta.values()),
                               wins=sum(d > 0 for d in delta.values()),
                               losses=sum(d < 0 for d in delta.values()),
                               ties=sum(d == 0 for d in delta.values()))
    return changes


def summarize(report, cohort, prior):
    require(set(report) == {"identity", "platform", "cpus", "changes", "passes"}, "wrong report fields")
    info = report["identity"]
    require(info == identity(info["binary_sha256"]), "development settings changed")
    before, patch = prior["spider"], report["changes"]
    require(patch.keys() <= before.keys(), "unknown page")
    for key, row in patch.items():
        require(isinstance(row, list) and len(row) == 5 and row != before[key], "invalid change")
        if row[4] == before[key][4]:
            require(row[:3] == before[key][:3], "counts changed on identical output")
    after = before | patch
    # Reuse the original validator with a separate commitment to this development run.
    # Each pass must match the expanded Spider rows and the original peer in order.
    expanded = dict(rows=dict(spider=after, trafilatura=prior["trafilatura"]), passes=report["passes"],
                    platform=report["platform"], cpus=report["cpus"], freeze_sha256=c.ex.commitment(info))
    summary = c.summarize(expanded, cohort, expanded["freeze_sha256"])
    summary["vs_spider_066"] = differences(before, after, cohort, sorted(cohort))
    for kind, group in summary["by_page_type"].items():
        keys = [k for k in sorted(cohort) if cohort[k][6] == kind]
        group["vs_spider_066"] = differences(before, after, cohort, keys)
    summary["page_changes"] = {
        k: dict(page_type=cohort[k][6], previous_status=before[k][3], status=after[k][3],
                word=f1(after[k], cohort[k][5], 1) - f1(before[k], cohort[k][5], 1),
                four=f1(after[k], cohort[k][5], 4) - f1(before[k], cohort[k][5], 4))
        for k in sorted(patch)
    }
    return summary


def verify(saved, cohort, prior):
    report = saved.copy()
    expected = report.pop("summary")
    summary = summarize(report, cohort, prior)
    require(c.ex.commitment(summary) == c.ex.commitment(expected), "development summary drift")
    return summary


def observe(workers, requests, refs, prior, md):
    rows, passes = {}, []
    for i, (order, pair) in enumerate(c.schedule(sorted(requests))):
        observations = []
        for name in pair:
            proc = workers[name]
            ns, kib, out = c.run_pass(proc, order, requests)
            if i == 0:
                proc.expected_exit = int(name == "spider" and any(s != "ok" for s, _ in out.values()))
                rows[name] = {k: c.counts(refs[k], text, status, md if text else None)
                              for k, (status, text) in out.items()}
                if name == "trafilatura":
                    require(rows[name] == prior[name], "Trafilatura reference drift")
            stamps = {k: [status, digest(text)] for k, (status, text) in out.items()}
            require(stamps == {k: r[3:] for k, r in rows[name].items()}, f"{name} output drift")
            observations.append([name, ns if i else None, kib, c.commitment(order, stamps)])
            del out
            print(f"Completed pass {i} for {name}", file=sys.stderr, flush=True)
        passes.append(observations)
    return {k: r for k, r in rows["spider"].items() if r != prior["spider"][k]}, passes


def measure(binary, repo, data, prior):
    from wcxb.mixed_sites import screen

    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    require(platform.python_version() == c.read(HERE / "freeze.json")["python"], "wrong Python")
    for package, pin in c.PACKAGES.items():
        require(version(package) == pin, f"expected {package}=={pin}")
    info = identity(digest(binary.read_bytes()))
    require(subprocess.check_output([binary, "--version"], text=True, timeout=10).strip() == CANDIDATE,
            "wrong Spider release")
    requests, refs = c.frames(screen.inputs(repo, data), data["retained"])
    md = c.engine()
    previous = signal.signal(signal.SIGALRM, c.eff.expired)
    try:
        with (c.eff.worker([binary, *c.FLAGS]) as spider,
              c.eff.worker([sys.executable, "-IB", c.__file__, "--peer"]) as peer):
            changes, passes = observe(dict(spider=spider, trafilatura=peer), requests, refs, prior, md)
    finally:
        signal.signal(signal.SIGALRM, previous)
    require(identity(digest(binary.read_bytes())) == info and baseline() == (data, prior),
            "binary, script or baseline changed")
    return dict(identity=info, platform=platform.platform(), cpus=sorted(os.sched_getaffinity(0)),
                changes=changes, passes=passes)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    for name in ("measure", "verify", "replay"):
        mode.add_argument("--" + name, type=Path, metavar="REPORT")
    cli.add_argument("--spider", type=Path)
    cli.add_argument("--wcxb", type=Path)
    args = cli.parse_args()
    if bool(args.spider) != bool(args.wcxb) or bool(args.verify) == bool(args.spider):
        cli.error("supply --spider and --wcxb only for --measure or --replay")
    if args.measure and args.measure.exists():
        cli.error("use a new report path")
    data, prior = baseline()
    if args.verify or args.replay:
        saved = c.read(args.verify or args.replay)
        summary = verify(saved, data["retained"], prior)
        if args.verify:
            print(json.dumps(summary, indent=2))
            return
        require(identity(digest(args.spider.read_bytes())) == saved["identity"], "wrong replay binary")
    report = measure(args.spider.resolve(strict=True), args.wcxb, data, prior)
    summary = summarize(report, data["retained"], prior)
    if args.measure:
        c.save(args.measure, dict(report, summary=summary))
    else:
        require(report["identity"] == saved["identity"] and report["changes"] == saved["changes"],
                "replay changed counts, status or output")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
