"""Measure Spider 0.68, 0.69 and live Trafilatura on two separate known WCXB cohorts.

From the repo root, pin --measure NEW --before BIN68 --after BIN69 --wcxb REPO
to one Linux CPU. Use --verify SAVED offline. Both accept --after-sha256 SHA.
Each cohort starts fresh workers. Rows are patches against the corresponding
0.67 archives for before and Trafilatura, and against before for after.
"""

import argparse
import json
import os
import platform
import signal
import subprocess
import sys
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path("benchmarks").resolve()))
from wcxb.mixed_sites import development as dev, unchanged
from wcxb.transfer import compare as transfer
from webmain.run import digest, require

c = dev.c
BEFORE = "448497b6801985bac25e29ef24469d2dd14620103180ac38beb33d7c52e589fb"
FREEZE = "b1a48218b55531bff2f5eb4e64512eea515ffa426e0890cb041961da5ef965c4"
TRANSFER = "4d9897c850ed765ef0d247e59d294fdc7d08ef826fc5e225aab42f9a73d1bf2a"
VERSIONS = dict(before="spider 0.68.0", after="spider 0.69.0")
READERS = (*VERSIONS, "trafilatura")
ORDERS = [seq[i:] + seq[:i] for seq in (READERS, READERS[::-1]) for i in range(3)]


def archive():
    mixed, prior = dev.baseline()
    path = c.HERE / "development.json"
    require(digest(path.read_bytes()) == unchanged.DEVELOPMENT, "changed mixed archive")
    saved = c.read(path)
    dev.verify(saved, mixed["retained"], prior)
    prior["spider"].update(saved["changes"])
    plan, manifest, results = (transfer.HERE / name for name in ("freeze.json", "manifest.json", "results.json"))
    require(digest(plan.read_bytes()) == FREEZE and digest(results.read_bytes()) == TRANSFER
            and c.read(plan) == transfer.protocol(manifest), "changed transfer archive or sources")
    data, saved = c.read(manifest), c.read(results)
    transfer.verify(saved, transfer.manifest(data), FREEZE, data["candidate_types"])
    require(len(mixed["retained"]) == 253 and len(data["retained"]) == 102, "wrong cohort size")
    return dict(mixed_sites=(mixed, prior), transfer=(data, saved["rows"]))


def identity(after):
    require(c.ex.SHA.fullmatch(after) and after != BEFORE, "wrong candidate digest")
    return dict(versions=VERSIONS, binary_sha256=dict(before=BEFORE, after=after), flags=c.FLAGS,
                python="3.12.14", packages=c.PACKAGES, rounds=len(ORDERS), wcxb=transfer.inventory.REV,
                archives=dict(mixed_sites=unchanged.DEVELOPMENT, transfer=TRANSFER),
                sources={p.name: digest(p.read_bytes()) for p in map(Path, (__file__, dev.__file__, unchanged.__file__))})


def schedule(keys):
    yield sorted(keys), READERS
    for i, readers in enumerate(ORDERS):
        yield sorted(keys, key=lambda k: digest(f"{i}/{k}")), readers


def observe(workers, requests, refs, prior, md, run_pass=c.run_pass):
    sources = dict(before=prior["spider"], trafilatura=prior["trafilatura"])
    changes, passes, warm = {}, [], {}
    for i, (order, readers) in enumerate(schedule(requests)):
        observations = []
        for name in readers:
            proc = workers[name]
            ns, kib, out = run_pass(proc, order, requests)
            require(out.keys() == requests.keys(), "wrong membership")
            stamps = {k: [status, digest(text)] for k, (status, text) in out.items()}
            if not i:
                proc.expected_exit = int(name in VERSIONS and any(s != "ok" for s, _ in stamps.values()))
                rows = {k: c.counts(refs[k], text, status, md if text else None)
                        for k, (status, text) in out.items()}
                changes[name] = {k: v for k, v in rows.items() if v != sources[name][k]}
                warm[name] = {k: v[3:] for k, v in rows.items()}
                if name == "before":
                    sources["after"] = rows
            require(stamps == warm[name], f"{name} output drift")
            observations.append([name, ns if i else None, kib, c.commitment(order, stamps)])
            del out
        passes.append(observations)
        print("Completed pass", i, file=sys.stderr, flush=True)
    return dict(changes=changes, passes=passes)


def measure(binaries, repo, info, sources):
    from wcxb.mixed_sites import screen

    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    cpu = next(iter(os.sched_getaffinity(0)))
    require(platform.python_version() == info["python"] and all(version(k) == v for k, v in c.PACKAGES.items()),
            "wrong Python or packages")
    for name, binary in binaries.items():
        require(digest(binary.read_bytes()) == info["binary_sha256"][name]
                and subprocess.check_output([binary, "--version"], text=True, timeout=10).strip() == VERSIONS[name],
                f"wrong {name} binary")
    commands = {k: [v, *c.FLAGS] for k, v in binaries.items()}
    commands["trafilatura"] = [sys.executable, "-IB", c.__file__, "--peer"]
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    groups = {}
    for group, (data, prior) in sources.items():
        print(group, file=sys.stderr, flush=True)
        cohort = data["retained"]
        inputs = screen.inputs(repo, data) if group == "mixed_sites" else transfer.inputs(repo, cohort)
        requests, refs = c.frames(inputs, cohort)
        with ExitStack() as stack:
            old = signal.signal(signal.SIGALRM, c.eff.expired)
            stack.callback(signal.signal, signal.SIGALRM, old)
            workers = {k: stack.enter_context(c.eff.worker(cmd)) for k, cmd in commands.items()}
            groups[group] = observe(workers, requests, refs, prior, c.engine())
    require({k: digest(v.read_bytes()) for k, v in binaries.items()} == info["binary_sha256"]
            and os.sched_getaffinity(0) == {cpu} and archive() == sources, "build, CPU or inputs changed")
    return dict(identity=info, platform=platform.platform(), cpu=cpu, groups=groups)


def timing(passes, rows):
    samples = {k: [] for k in READERS}
    stamps = {k: {p: row[3:] for p, row in rows[k].items()} for k in READERS}
    for i, ((keys, names), group) in enumerate(zip(schedule(rows["before"]), passes, strict=True)):
        for name, (reader, ns, kib, sha) in zip(names, group, strict=True):
            require(reader == name and sha == c.commitment(keys, stamps[name]), "worker or output drift")
            require(type(kib) is int and kib > 0, "invalid retained PSS")
            if i:
                require(type(ns) is int and ns > 0, "invalid time")
                samples[name].append((ns, kib))
            else:
                require(ns is None, "timed warmup")
    result = {}
    for name, values in samples.items():
        times, memory = zip(*values)
        ratios = [x / y[0] for x, y in zip(times, samples["after"], strict=True)]
        result[name] = dict(pages_s=len(rows[name])*1e9/median(times), median_wall_ns=median(times),
                            retained_pss_kib=median(memory), median_paired_ns_over_after=median(ratios),
                            after_faster_rounds=sum(r > 1 for r in ratios))
    return result


def summarize_group(group, data, prior):
    cohort, patch = data["retained"], group["changes"]
    require(set(group) == {"changes", "passes"} and set(patch) == set(READERS), "invalid group")
    before = prior["spider"] | patch["before"]
    rows = dict(before=before, after=before | patch["after"], trafilatura=prior["trafilatura"] | patch["trafilatura"])
    for name, source in (("before", prior["spider"]), ("after", before), ("trafilatura", prior["trafilatura"])):
        require(all(k in source and v[3:] != source[k][3:] for k, v in patch[name].items()), "bad patch")
    keys = sorted(cohort)
    readers, paired = {}, {}
    for name in VERSIONS:
        pair = dict(spider=rows[name], trafilatura=rows["trafilatura"])
        c.validate(pair, cohort)
        result = c.scores(pair, cohort, keys, primary=name == "after")
        readers[name] = result["readers"]["spider"]
        readers["trafilatura"] = result["readers"]["trafilatura"]
        paired[name + "_minus_trafilatura"] = result["word"]
    return dict(pages=len(keys), sites=result["sites"], readers=readers, word=paired,
                after_minus_before=dev.differences(before, rows["after"], cohort, keys),
                changed={k: len(v) for k, v in patch.items()}, timing=timing(group["passes"], rows))


def summarize(report, info, sources):
    require(set(report) == {"identity", "platform", "cpu", "groups"} and report["groups"].keys() == sources.keys()
            and c.ex.commitment(report["identity"]) == c.ex.commitment(info)
            and report["platform"].startswith("Linux-") and type(report["cpu"]) is int and report["cpu"] >= 0,
            "wrong protocol or environment")
    require(not report["groups"]["mixed_sites"]["changes"]["before"], "published mixed baseline drift")
    groups = {k: summarize_group(report["groups"][k], *v) for k, v in sources.items()}
    return dict(groups=groups, observations_sha256=c.ex.commitment(report))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--measure", type=Path)
    action.add_argument("--verify", type=Path)
    cli.add_argument("--after-sha256")
    for name in (*VERSIONS, "wcxb"):
        cli.add_argument("--" + name, type=Path)
    args = cli.parse_args()
    if any(bool(v) != bool(args.measure) for v in (args.before, args.after, args.wcxb)):
        cli.error("provide --before, --after and --wcxb only for --measure")
    if args.measure:
        if args.measure.exists():
            cli.error("use a new report path")
        binaries = {k: getattr(args, k).resolve(strict=True) for k in VERSIONS}
        sha = digest(binaries["after"].read_bytes())
    else:
        report = c.read(args.verify)
        saved = report.pop("summary")
        sha = report["identity"]["binary_sha256"]["after"]
    require(args.after_sha256 in (None, sha), "wrong 0.69 digest")
    sources = archive()
    if args.measure:
        report = measure(binaries, args.wcxb, identity(sha), sources)
    summary = summarize(report, identity(sha), sources)
    if args.measure:
        c.save(args.measure, dict(report, summary=summary))
    else:
        require(c.ex.commitment(saved) == c.ex.commitment(summary), "summary drift")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
