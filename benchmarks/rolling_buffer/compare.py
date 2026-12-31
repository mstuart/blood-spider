"""Compare two rolling HTTP builds with the second build's fixed window."""

import argparse
import json
import platform
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "refill_memory"))
import measure as m
from fixture import digest

ROUNDS = 12
CASES = {
    "before_rolling": ("before", "rolling"),
    "after_rolling": ("after", "rolling"),
    "after_fixed": ("after", "window16"),
}
MODES = {"http": list(CASES)}
COUNTERS = ("requests", "connections", "rows", "elapsed_ns", "active_ns", "maxrss_kib",
            "tree_pss_kib", "complete_samples")
FIELDS = {*COUNTERS, "case", "round", "mode", "binary_sha256", "output_sha256",
          "semantic_sha256", "quota_hits", "samples"}


def config():
    cfg = m.config(MODES)
    cfg["sources"].update(m.hashes({"comparison": Path(__file__)}))
    # The imported HTTPS helper fixture has a version assertion that
    # changes with every release and never executes for this HTTP trial.
    server = m.FILES["server"].read_bytes()
    neutral, changed = re.subn(rb'== "BloodSpider/[0-9]+[.][0-9]+[.][0-9]+"', b'== "BloodSpider/VERSION"', server)
    m.require(changed == 1, "review the HTTPS fixture user-agent check")
    del cfg["sources"]["server"]
    cfg["sources"]["server_without_release"] = m.network.sha(neutral)
    return dict(cfg, rounds=ROUNDS, window=16, delay_ms=0, retries=0)


def expected(url, count):
    """Derive the entire ordered JSONL stream independently of either build."""
    pairs = [(url + path, f"Title {i}") for i, path in enumerate(m.network.fixture(count))]
    fp = dict(tag="", id="", classes="", itemprop="", parent="", label="", prefix="",
              markers=[], anchor=dict(name="", value=""), repeated=False)
    lines = bytearray()
    for source, title in pairs:
        check = dict(name="value", value=title, witness_value="", status="ok", confidence=100,
                     detail="", fingerprint=fp)
        row = dict(source=source, key="0", ok=True, data=dict(value=title), checks=[check])
        lines.extend(json.dumps(row, separators=(",", ":")).encode() + b"\n")
    return m.network.sha(lines), m.semantic(pairs)


def live(paths):
    builds = m.hashes(paths)
    m.require(builds["before"] != builds["after"], "choose two different builds")
    versions = {k: subprocess.check_output([p, "--version"], text=True, timeout=10).strip()
                for k, p in paths.items()}
    result = dict(config=config(), binaries=builds, versions=versions, python=platform.python_version(),
                  linux=platform.release(), machine=platform.machine(), groups={})
    env = m.network.environment()
    for name, dims in m.WORKS.items():
        pages = m.documents(*dims)
        fixture = [sum(map(len, pages.values())), digest(pages)]
        rows = []
        with m.origin("http", None, pages) as site:
            outputs = expected(site.url, len(pages))
            for i, case in m.schedule(MODES["http"], ROUNDS):
                build, mode = CASES[case]
                row = m.trial(site, mode, {"spider": paths[build]}, env)
                m.require(row["case"] == mode and (row["output_sha256"], row["semantic_sha256"]) == outputs,
                          f"{name} round {i} {case} returned unexpected output")
                row.update(round=i, case=case, mode=mode, binary_sha256=builds[build])
                row["tree_pss_kib"], row["complete_samples"] = m.memory(row, "http")
                rows.append(row)
        result["groups"][name] = dict(origin=site.url, fixture=fixture, rows=rows,
                                      summary=m.summary(rows, "http", MODES))
    m.require(builds == m.hashes(paths), "binaries changed during comparison")
    return result


def verify(result):
    m.require(result["config"] == config() and m.JOBS == 4, "runner or settings changed")
    builds = result["binaries"]
    m.require(set(builds) == set(result["versions"]) == {"before", "after"}
              and len(set(builds.values())) == 2
              and all(re.fullmatch("[a-f0-9]{64}", v) for v in builds.values()), "invalid binaries")
    m.require(all(re.fullmatch(r"spider \d+\.\d+\.\d+", v) for v in result["versions"].values()),
              "invalid versions")
    m.require(all(isinstance(result[k], str) and result[k] for k in ("linux", "machine", "python")),
              "missing runtime")
    groups = result["groups"]
    m.require(set(groups) == set(m.WORKS), "wrong workloads")
    for name, dims in m.WORKS.items():
        group = groups[name]
        m.require(group["fixture"] == list(m.fingerprint(*dims)), "wrong fixture")
        url = group["origin"]
        m.require(re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}", url)
                  and int(url.rsplit(":", 1)[1]) <= 65535, "invalid loopback origin")
        count = dims[0]
        outputs = expected(url, count)
        rows = group["rows"]
        m.require([(r["round"], r["case"]) for r in rows] == list(m.schedule(MODES["http"], ROUNDS)),
                  "missing, duplicate or misordered trial")
        for r in rows:
            build, mode = CASES[r["case"]]
            m.require(set(r) == FIELDS and type(r["round"]) is int and r["mode"] == mode
                      and r["binary_sha256"] == builds[build], "invalid trial or build")
            m.require(all(type(r[k]) is int and r[k] > 0 for k in COUNTERS)
                      and r["active_ns"] < r["elapsed_ns"], "invalid counters")
            m.require((r["requests"], r["connections"], r["rows"]) == (count + 1, 4, count)
                      and (r["output_sha256"], r["semantic_sha256"]) == outputs, "incorrect crawl")
            hits = r["quota_hits"]
            m.require(hits is None or (type(hits) is int and hits >= 0), "invalid quota count")
            m.require(m.memory(r, "http") == (r["tree_pss_kib"], r["complete_samples"]), "bad samples")
        m.require(m.summary(rows, "http", MODES) == group["summary"], "incorrect summary")
    return sum(len(g["rows"]) for g in groups.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--run", type=Path, metavar="REPORT")
    action.add_argument("--verify", type=Path, metavar="REPORT")
    parser.add_argument("--before", type=Path)
    parser.add_argument("--after", type=Path)
    args = parser.parse_args()
    if args.verify:
        if args.before or args.after:
            parser.error("verification takes only a report")
        result = json.loads(args.verify.read_bytes())
    else:
        if sys.platform != "linux" or not args.before or not args.after or args.run.exists():
            parser.error("use Linux with --before, --after and a new report path")
        result = live({"before": args.before.resolve(strict=True), "after": args.after.resolve(strict=True)})
    print(f"Verified {verify(result)} crawls")
    if args.run:
        with args.run.open("x") as report:
            json.dump(result, report, separators=(",", ":"))
            report.write("\n")
    print(json.dumps({name: g["summary"] for name, g in result["groups"].items()}, indent=2))


if __name__ == "__main__":
    main()
