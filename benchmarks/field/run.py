"""Cold JSONL processes. Check every page. Linux ru_maxrss is in KiB."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent


def sample(command, folder):
    with (folder / "pages.jsonl").open("rb") as pages, tempfile.TemporaryFile() as output:
        then = time.perf_counter_ns()
        run = subprocess.run(command, stdin=pages, stdout=output, timeout=240, check=False)
        ns = time.perf_counter_ns() - then
        if run.returncode not in (0, 1):
            raise RuntimeError(f"worker exited {run.returncode}")
        peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        output.seek(0)
        mismatches = []
        with (folder / "labels.jsonl").open() as labels:
            for line, expected in zip(output, labels, strict=True):
                name, title = json.loads(expected)
                row = json.loads(line)
                if not row.get("ok") or row.get("values") != [title]:
                    mismatches.append(name)
        return dict(ns=ns, peak_kib=peak, mismatches=mismatches, exit=run.returncode)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--spider", type=Path)
    p.add_argument("--baseline", type=Path)
    p.add_argument("--workers", type=Path)
    p.add_argument("--rounds",type=int,default=3)
    p.add_argument("--sample", nargs=argparse.REMAINDER)
    args = p.parse_args()
    if args.sample:
        print(json.dumps(sample(args.sample, args.folder)))
        return
    if platform.system() != "Linux" or not args.spider or args.rounds < 1:
        p.error("provide --spider on Linux and a positive round count")
    labels = (args.folder/"labels.jsonl").read_bytes()
    inputs = hashlib.sha256((args.folder/"pages.jsonl").read_bytes()).hexdigest()
    if (inputs != "1c9eaf0c973023f69edb851f5a800e35ae4c79451bca32289f1282b4dcd66ca6"
        or hashlib.sha256(labels).hexdigest() != "ca47a1b5edaa30bc4d486c8f06757da3489d3fe263810e53cd708d402f6132d9"):
        raise ValueError("unexpected corpus")
    commands = {"spider":[args.spider.resolve(),"batch","css","title"]}
    if args.baseline:
        commands["baseline"] = [args.baseline.resolve(), "batch","css","title"]
    if args.workers:
        for worker in ("scrapling","lxml","scrapy","selectolax"):
            commands[worker] = [sys.executable, "-B", HERE/"worker.py",worker]
        commands["cheerio"] = ["node",HERE/"worker.mjs"]
        for worker in ("goquery","colly","rust"):
            commands[worker] = [args.workers.resolve()/f"field-{worker}"]
    records = {k:[] for k in commands}
    for iteration in range(args.rounds):
        keys = list(commands)
        offset = iteration * len(keys)//args.rounds
        for name in keys[offset:]+keys[:offset]:
            row = json.loads(subprocess.check_output([sys.executable, "-B", __file__, args.folder,
                                                      "--sample", *commands[name]], timeout=260))
            print(iteration, name, round(row["ns"]/1e9,3), len(row["mismatches"]),file=sys.stderr, flush=True)
            records[name].append(row)
    summary = {}
    for key, rows in records.items():
        if any(r["mismatches"] != rows[0]["mismatches"] for r in rows):
            raise ValueError("inconsistent answers")
        summary[key] = dict(exact=10000-len(rows[0]["mismatches"]),
                            median_ms=round(statistics.median(r["ns"] for r in rows)/1e6,3),
                            max_kib=max(r["peak_kib"] for r in rows))
    print(json.dumps(dict(system=platform.platform(), input_sha256=inputs,
                          version=subprocess.check_output([args.spider.resolve(),"--version"],text=True).strip(),
                          binary=hashlib.sha256(args.spider.read_bytes()).hexdigest(),
                          summary=summary,samples=records),indent=2))
    if summary["spider"]["exact"] != 10000:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
