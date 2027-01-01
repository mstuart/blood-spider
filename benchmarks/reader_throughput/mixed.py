"""Compare prose --markdown --large-file on known WebMainBench development pages.

Only the two Spider builds run. Trafilatura Markdown counts come from the pinned
archives. Verification checks report consistency. Replay also checks both builds
and every page against the local corpus.
"""

import argparse
import json
import platform
import re
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure
import protocol as p
from run import digest, f1, require

CLIENT = measure.BINDING / "blood_spider/__init__.py"
VERSIONS = {"baseline": "spider 0.46.0", "spider": "spider 0.47.0"}
NEXT = {"baseline": "spider 0.47.0", "spider": "spider 0.48.0"}
PAIRS = {
    "46-47": VERSIONS,
    "47-48": NEXT,
    "48-49": {"baseline": "spider 0.48.0", "spider": "spider 0.49.0"},
    "49-50": {"baseline": "spider 0.49.0", "spider": "spider 0.50.0"},
    "50-52": {"baseline": "spider 0.50.0", "spider": "spider 0.52.0"},
    "52-53": {"baseline": "spider 0.52.0", "spider": "spider 0.53.0"},
    "53-54": {"baseline": "spider 0.53.0", "spider": "spider 0.54.0"},
    "62-63": {"baseline": "spider 0.62.0", "spider": "spider 0.63.0"},
    "63-64": {"baseline": "spider 0.63.0", "spider": "spider 0.64.0"},
    "64-65": {"baseline": "spider 0.64.0", "spider": "spider 0.65.0"},
    "65-66": {"baseline": "spider 0.65.0", "spider": "spider 0.66.0"},
    "66-67": {"baseline": "spider 0.66.0", "spider": "spider 0.67.0"},
    "67-68": {"baseline": "spider 0.67.0", "spider": "spider 0.68.0"},
    "68-69": {"baseline": "spider 0.68.0", "spider": "spider 0.69.0"},
    "61-62": {"baseline": "spider 0.61.0", "spider": "spider 0.62.0"},
    "54-56": {"baseline": "spider 0.54.0", "spider": "spider 0.56.0"},
}
ARCHIVE = "trafilatura_md"


def group(keys, rows, previous, cohort):
    readers, paired = {}, {}
    for name in (*VERSIONS, ARCHIVE):
        values = [previous[k][name] if name == ARCHIVE else rows[k][name] for k in keys]
        readers[name] = {
            "zero_tokens": sum(r[0] == 0 for r in values),
            "statuses": {s: sum(r[3] == s for r in values) for s in ("ok", "empty", "error")},
        }
        for n, metric in ((1, "word_f1"), (4, "four_f1")):
            scores = [f1(r, previous[k]["words"], n) for k, r in zip(keys, values, strict=True)]
            readers[name][metric] = mean(scores)
            if name != "spider":
                changes = [f1(rows[k]["spider"], previous[k]["words"], n) - score
                           for k, score in zip(keys, scores, strict=True)]
                paired.setdefault("spider_minus_" + name, {})[metric] = dict(
                    wins=sum(d > 0 for d in changes), losses=sum(d < 0 for d in changes),
                    ties=changes.count(0), difference=mean(changes))
    changed = sum(rows[k]["baseline"][3:] != rows[k]["spider"][3:] for k in keys)
    return dict(pages=len(keys), sites=len({cohort[k][0] for k in keys}),
                changed_from_baseline=changed, readers=readers, paired=paired)


def summarize(report, versions=VERSIONS):
    cohort, previous, _, corpus = p.inputs()
    sample = p.sample(cohort, report["frame_bytes"], False)
    rows = report["rows"]
    require(rows.keys() == cohort.keys(), "wrong pages")
    for key, pair in rows.items():
        require(pair.keys() == VERSIONS.keys(), "wrong readers")
        for row in pair.values():
            p.check_row(row, previous[key]["words"], "spider")
            require(row[2] <= max(0, row[1] - 3), "impossible four-gram count")
    env = report["environment"]
    require(set(env) == {"python", "versions", "binary_sha256", "client_sha256"}
            and re.fullmatch(r"3\.12\.\d+", env["python"]) and env["versions"] == versions,
            "wrong versions")
    hashes = env["binary_sha256"]
    require(hashes.keys() == VERSIONS.keys() and len(set(hashes.values())) == 2
            and all(re.fullmatch("[0-9a-f]{64}", h) for h in (*hashes.values(), env["client_sha256"])),
            "invalid executable or client digest")
    return {
        "development_only": True, "mode": "prose --markdown --large-file",
        "corpus_sha256": corpus, "manifest_sha256": p.PIN,
        "packages": p.prospective.protocol()["packages"],
        "observations_sha256": p.fingerprint([env, report["frame_bytes"], rows]),
        "all": group(sorted(rows), rows, previous, cohort),
        "sample": group(sample, rows, previous, cohort),
        "other": group(sorted(rows.keys() - set(sample)), rows, previous, cohort),
    }


def verify(report, versions=VERSIONS):
    require(set(report) == {"environment", "frame_bytes", "rows", "summary"}, "wrong fields")
    require(p.canonical(report["summary"]) == p.canonical(summarize(report, versions)), "wrong summary")


def read_pages(binary, pages):
    import blood_spider

    require(Path(blood_spider.__file__).resolve() == CLIENT, "wrong Python client")
    outputs = {}
    with blood_spider.Spider(binary).prose_session(markdown=True, large_file=True) as session:
        for key in sorted(pages):
            reply, = session.prose_many([pages[key][0]])
            outputs[key] = measure.interpret("spider", reply)
    return outputs


def compare(binaries, corpus, saved=None, versions=VERSIONS):
    require(sys.version_info[:2] == (3, 12), "use Python 3.12")
    for package, pin in p.prospective.protocol()["packages"].items():
        require(version(package) == pin, f"expected {package}=={pin}")
    cohort, previous, ids, pin = p.inputs()
    pages = p.prospective.load_pages(corpus.read_bytes(), cohort, ids, pin)
    keys = sorted(cohort)
    sizes = [len(json.dumps(pages[k][0], ensure_ascii=False).encode()) for k in keys]
    p.sample(cohort, sizes, False)

    def identity():
        return {name: digest(path.read_bytes()) for name, path in binaries.items()}, digest(CLIENT.read_bytes())

    hashes, client = identity()
    if saved:
        env = saved["environment"]
        require(env["versions"] == versions, "wrong replay versions")
        require((hashes, client) == (env["binary_sha256"], env["client_sha256"]), "reader changed")
    for name, path in binaries.items():
        output = subprocess.check_output([path, "--version"], text=True, timeout=10)
        require(output.strip() == versions[name], "wrong " + name + " version")
    # The shared scorer takes a pair with fixed slot names. Relabel the second
    # slot immediately, keeping the archived Trafilatura rows separate.
    outputs = {"spider": read_pages(binaries["spider"], pages),
               "trafilatura": read_pages(binaries["baseline"], pages)}
    require(identity() == (hashes, client), "reader changed during comparison")
    rows = measure.score(keys, pages, previous, outputs)
    for pair in rows.values():
        pair["baseline"] = pair.pop("trafilatura")
    if saved:
        require(rows == saved["rows"], "output, status or counts changed")
        return saved
    env = dict(python=platform.python_version(), versions=versions.copy(),
               binary_sha256=hashes, client_sha256=client)
    report = dict(environment=env, frame_bytes=sizes, rows=rows)
    report["summary"] = summarize(report, versions)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    for name in ("verify", "measure", "replay"):
        mode.add_argument("--" + name, type=Path)
    for name in (*VERSIONS, "corpus"):
        cli.add_argument("--" + name, type=Path)
    cli.add_argument("--pair", choices=tuple(PAIRS), default="46-47",
                     help="require the specified pair of Spider releases")
    args = cli.parse_args()
    versions = PAIRS[args.pair]
    inputs = (args.baseline, args.spider, args.corpus)
    if (args.verify and any(inputs)) or (not args.verify and not all(inputs)):
        cli.error("supply --baseline, --spider and --corpus only for measurement or replay")
    if args.measure and args.measure.exists():
        cli.error("use a new report path")
    report = None
    if args.verify or args.replay:
        report = json.loads((args.verify or args.replay).read_bytes(), object_pairs_hook=p.unique)
        verify(report, versions)
    if not args.verify:
        binaries = {name: getattr(args, name).resolve(strict=True) for name in VERSIONS}
        report = compare(binaries, args.corpus, report, versions)
        if args.measure:
            p.prospective.save(args.measure, report)
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
