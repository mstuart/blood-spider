"""Score Dragnet article bodies or verify the recorded measurements offline."""

import argparse
import json
import platform
import re
import sys
from collections import defaultdict
from hashlib import sha256
from math import fsum
from pathlib import Path
from random import Random
from statistics import quantiles
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare import (
    ARCHIVES,
    MANIFEST,
    REVISION,
    articles,
    check,
    domain,
    files,
    labels,
    url_key,
)

PIN = "2250dd3d2b007d2c19177b76119b1ac4f23927a3b453bbe0b98fde8e4c558408"
ARCHIVE_PINS = {
    "dev": "e930ba9ddba1e9c6a18a914f38029f52f677674af850fb5df71ac96b069e04f0",
    "holdout": "008dd88d5250c55a7630a17d4dc47660c65f7e45dddaa690e791d70b0bf98f47",
}
VERSIONS = {"spider": "spider 0.13.0", "previous": "spider 0.12.0", "trafilatura": "2.4.0"}
COLUMNS = articles.COLUMNS + ["status", "output_sha256"]
SEED, SAMPLES = 1300, 10000


def digest(text):
    return sha256(text.encode()).hexdigest()


def selection(split):
    raw = MANIFEST.read_bytes()
    check(sha256(raw).hexdigest() == PIN, "unexpected split manifest")
    manifest = json.loads(raw)
    check(manifest["revision"] == REVISION and manifest["archives"] == ARCHIVES, "unexpected data source")
    rows = manifest["rows"]
    groups = {}
    for name, n, count in (("dev", 200, 33), ("holdout", 292, 47)):
        sites = [row[0] for row in rows.values() if row[1] == name]
        groups[name] = set(sites)
        check(len(sites) == n and len(groups[name]) == count, "unexpected split size")
    check(groups["dev"].isdisjoint(groups["holdout"]), "domain overlap")
    return {key: row for key, row in rows.items() if row[1] == split}


def scores(rows):
    statuses = [r[4] for r in rows]
    return dict(
        articles.summarize([r[:4] for r in rows]),
        exact=sum(r[3] for r in rows),
        abstentions=statuses.count("abstain"),
        errors=sum(s not in ("ok", "abstain", "empty") for s in statuses),
    )


def intervals(pages, readers):
    # Each draw includes all pages on a chosen domain, including repetitions.
    sites = defaultdict(list)
    for i, (site, *_) in enumerate(pages.values()):
        sites[site].append(i)

    def totals(rows, indices):
        ratios = [articles.page_scores(*rows[i][:3]) for i in indices]
        ps = [p for p, _ in ratios if p is not None]
        return fsum(ps), len(ps), fsum(r for _, r in ratios), len(ratios)

    def resample(groups, indices):
        p, np, r, nr = map(fsum, zip(*(groups[i] for i in indices)))
        return articles.harmonic(p / np if np else 0.0, r / nr)

    groups = {
        name: [totals(run["rows"], indices) for indices in sites.values()] for name, run in readers.items()
    }
    rng = Random(SEED)
    draws = {"previous": [], "trafilatura": []}
    for _ in range(SAMPLES):
        indices = rng.choices(range(len(sites)), k=len(sites))
        current = resample(groups["spider"], indices)
        for name, values in draws.items():
            values.append(current - resample(groups[name], indices))
    result = {}
    for name, changes in draws.items():
        bounds = quantiles(changes, n=40, method="inclusive")
        delta = readers["spider"]["scores"]["f1"] - readers[name]["scores"]["f1"]
        result[name] = {"delta": round(delta, 8), "low": round(bounds[0], 8), "high": round(bounds[-1], 8)}
    return {"domains": len(sites), "seed": SEED, "draws": SAMPLES, "f1_differences": result}


def benchmark(args, pages):
    import trafilatura
    from quality.run import checked_versions

    checked_versions()
    binaries = {"spider": args.spider.resolve(), "previous": args.baseline.resolve()}
    readers = {name: articles.binary_info(path) for name, path in binaries.items()}
    readers["trafilatura"] = {"version": trafilatura.__version__}
    for name, run in readers.items():
        check(run["version"] == VERSIONS[name], f"expected {VERSIONS[name]}")
        run["rows"] = []

    meta = labels(args.dragnet)
    keys = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for key, html in files(args.dragnet, "html"):
            if key not in pages:
                continue
            keys.append(key)
            item = meta[key]
            site = domain(url_key(item["url"])[0])
            reference = articles.TOKEN.findall(item["text"])
            check(
                pages[key]
                == [digest(site)[:16], args.split, digest(html), digest(item["text"]), len(reference)],
                f"input mismatch {key}",
            )
            path.write_bytes(html.encode())
            predictions = {name: articles.extract(binary, path) for name, binary in binaries.items()}
            try:
                text = trafilatura.extract(html, include_comments=False)
                predictions["trafilatura"] = (text or "", "abstain" if text is None else "ok")
            except Exception as exc:  # noqa: BLE001 - keep failed pages in the denominator
                predictions["trafilatura"] = ("", type(exc).__name__)
            for name, (text, status) in predictions.items():
                if status == "ok" and not text.strip():
                    status = "empty"
                counts = articles.compare(reference, articles.TOKEN.findall(text))
                readers[name]["rows"].append([*counts, status, digest(text)])
    check(keys == list(pages), "unexpected page order")
    for name, run in readers.items():
        if name in binaries:
            check(
                run["sha256"] == articles.binary_info(binaries[name])["sha256"], "binary changed during run"
            )
        run["scores"] = scores(run["rows"])
    return {
        "split": args.split,
        "manifest_sha256": PIN,
        "python": platform.python_version(),
        "pages": len(keys),
        "columns": COLUMNS,
        "readers": readers,
        "bootstrap": intervals(pages, readers),
    }


def verify(report, split, pages):
    check(report["split"] == split and report["manifest_sha256"] == PIN, "split mismatch")
    check(report["pages"] == len(pages) and report["columns"] == COLUMNS, "wrong dimensions")
    readers = report["readers"]
    check(readers.keys() == VERSIONS.keys(), "unexpected reader set")
    for name, run in readers.items():
        check(run["version"] == VERSIONS[name], "unexpected reader version")
        if name != "trafilatura":
            check(re.fullmatch("[0-9a-f]{64}", run["sha256"]), "invalid executable hash")
        for row, page in zip(run["rows"], pages.values(), strict=True):
            matched, extra, missing, exact, status, output = row
            check(all(type(n) is int and n >= 0 for n in row[:4]), "invalid count")
            check(matched + missing == max(1, page[-1] - 3), "wrong reference length")
            check(exact in (0, 1) and (not exact or extra == missing == 0), "invalid exact match")
            check(re.fullmatch("[0-9a-f]{64}", output), "invalid output digest")
            check(isinstance(status, str) and status, "invalid status")
            if status != "ok":
                check(matched + extra == 0, "tokens in empty output")
                check(status == "empty" or output == digest(""), "nonempty failure")
            else:
                check(output != digest(""), "empty success")
        check(run["scores"] == scores(run["rows"]), "score mismatch")
    check(report["bootstrap"] == intervals(pages, readers), "paired interval mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "holdout"], default="dev")
    parser.add_argument("--verify", action="store_true")
    for flag in ("dragnet", "spider", "baseline", "output"):
        parser.add_argument("--" + flag, type=Path)
    args = parser.parse_args()
    pages = selection(args.split)
    if args.verify:
        path = args.output or MANIFEST.with_name(args.split + ".json")
        raw = path.read_bytes()
        if not args.output:
            check(sha256(raw).hexdigest() == ARCHIVE_PINS[args.split], "saved evidence changed")
        report = json.loads(raw)
        verify(report, args.split, pages)
    else:
        if not all((args.dragnet, args.spider, args.baseline, args.output)):
            parser.error("supply --dragnet, --spider, --baseline, and --output")
        if args.output.exists():
            parser.error("choose a new output file")
        report = benchmark(args, pages)
        verify(report, args.split, pages)
        with args.output.open("x") as file:
            json.dump(report, file, indent=2)
            file.write("\n")
    print(args.split, report["pages"], report["bootstrap"])
    for name, run in report["readers"].items():
        print(name, run["scores"])


if __name__ == "__main__":
    main()
