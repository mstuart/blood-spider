#!/usr/bin/env python3
"""Measure article text against the expected markup of Go Readability fixtures."""

import argparse
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import platform
from random import Random
import re
from statistics import quantiles
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from articles.run import (COLUMNS, TOKEN, binary_info, blob, compare, digest, extract,
                          harmonic, page_scores, read_html, summarize)
from snippets.run import corpus_pages

MODULE = "codeberg.org/readeck/go-readability/v2@v2.1.3"
REVISION = "66bcc21111f5de540fe6a19943055c673054f918"
MANIFEST = "013081d88c7870987cdce1e653dcab6d2bfba80aca2f82ceae0dd3237ed83312"
PRIOR = {
    "scrapinghub": (181, "4a968f5629918a506ebdb7400847073e4f9f5af5d60dcde43700be08ca211651"),
    "snippets": (1018, "e12f40f340194e5d9f0a0ec9f24213b58d8143937409235cc04d7047d8c56d47"),
}
VERSIONS = {"spider": "spider 0.6.0", "previous": "spider 0.5.0", "trafilatura": "2.4.0"}
RESULTS = Path(__file__).with_name("results.json")
PAGE_COLUMNS = ["id", "input_sha256", "expected_sha256", "reference_words"]


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def hexdigest(data):
    return sha256(data).hexdigest()


def previous_inputs(repos=None):
    prior = json.loads(RESULTS.with_name("previous.json").read_text())
    require(set(prior) == set(PRIOR), "unexpected previous corpora")
    for name, (count, pin) in PRIOR.items():
        rows = prior[name]
        require(len(rows) == count and hexdigest("\n".join(rows).encode()) == pin, name)
    if repos:
        from trafilatura.utils import decode_file
        articles, snippets = repos
        ids = json.loads(blob(articles, "ground-truth.json"))
        a = sorted(hexdigest(read_html(articles, key, True)[0].encode()) for key in ids)
        b = sorted(hexdigest(decode_file(raw).encode()) for _, raw in corpus_pages(snippets))
        require(prior == {"scrapinghub": a, "snippets": b}, "previous inputs differ from pinned checkouts")
    return {key: set(values) for key, values in prior.items()}


def reference_tokens(markup):
    from lxml import html
    if not markup.strip():
        return []
    parser = html.HTMLParser(encoding="utf-8", no_network=True)
    document = html.document_fromstring(markup, parser=parser)
    visible = "//body//text()[not(ancestor::script or ancestor::style or ancestor::noscript or ancestor::template)]"
    return TOKEN.findall(" ".join(document.xpath(visible)))


def manifest(pages):
    return hexdigest(json.dumps([row[:3] for row in pages], separators=(",", ":")).encode())


def inputs(root):
    # Recheck both files in every pair before any reader runs.
    pages, sources = [], []
    for path in sorted(p for p in root.iterdir() if p.is_dir()):
        raw = (path / "source.html").read_bytes()
        markup = (path / "expected.html").read_bytes()
        pages.append([path.name, hexdigest(raw), hexdigest(markup)])
        sources.append((raw, markup))
    require(len(pages) == 134 and manifest(pages) == MANIFEST, "unexpected fixture manifest")
    return pages, sources


def scores(run):
    rows = run["rows"]
    failures = run["failures"]
    abstained = sum(status == "abstain" for status in failures.values())
    return dict(**summarize(rows), exact=sum(row[3] for row in rows),
                abstained=abstained, errors=len(failures) - abstained)


def intervals(readers):
    def bootstrap(pairs, sample):
        precision, recall = [], []
        for i in sample:
            p, r = pairs[i]
            if p is not None:
                precision.append(p)
            if r is not None:
                recall.append(r)
        return harmonic(fsum(precision) / len(precision) if precision else 0.,
                        fsum(recall) / len(recall) if recall else 0.)

    ratios = {key: [page_scores(*row[:3]) for row in run["rows"]] for key, run in readers.items()}
    count = len(ratios["spider"])
    seed, samples = 500, 10000
    rng = Random(seed)
    draws = {"previous": [], "trafilatura": []}
    for _ in range(samples):
        indices = rng.choices(range(count), k=count)
        current = bootstrap(ratios["spider"], indices)
        for key, changes in draws.items():
            changes.append(current - bootstrap(ratios[key], indices))
    paired = {}
    for key, changes in draws.items():
        bounds = quantiles(changes, n=40, method="inclusive")
        delta = readers["spider"]["scores"]["f1"] - readers[key]["scores"]["f1"]
        paired[key] = dict(delta=round(delta, 8), low=round(bounds[0], 8), high=round(bounds[-1], 8))
    return dict(seed=seed, samples=samples, f1_differences=paired)


def overlap(pages, prior):
    return {key: [name for name, source, _, _ in pages if source in hashes] for key, hashes in prior.items()}


def measure(args):
    import lxml.etree
    import trafilatura
    probe = b"<p>One<script>skip</script>two<style>skip</style><i>three</i><noscript>skip</noscript> four</p>"
    require(reference_tokens(probe) == ["One", "two", "three", "four"], "reference tokenization")
    pages, sources = inputs(args.corpus)
    prior = previous_inputs()
    binaries = {"spider": args.spider.resolve(), "previous": args.baseline.resolve()}
    readers = {key: binary_info(path) for key, path in binaries.items()}
    readers["trafilatura"] = dict(version=trafilatura.__version__)
    for name, run in readers.items():
        require(run["version"] == VERSIONS[name], f"expected {VERSIONS[name]}")
        run.update(rows=[], failures={})
    outputs = {key: [] for key in readers}
    repaired = []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.html"
        for page, (raw, markup) in zip(pages, sources, strict=True):
            reference = reference_tokens(markup)
            page.append(len(reference))
            html = raw.decode("utf-8", errors="replace")
            utf8 = html.encode()
            if utf8 != raw:
                repaired.append(page[0])
            path.write_bytes(utf8)
            results = {name: extract(binary, path) for name, binary in binaries.items()}
            try:
                results["trafilatura"] = trafilatura.extract(html, include_comments=False) or "", "ok"
            except Exception as exc:
                results["trafilatura"] = "", type(exc).__name__
            for key, (text, status) in results.items():
                if status != "ok":
                    readers[key]["failures"][page[0]] = status
                outputs[key].append(text)
                readers[key]["rows"].append(list(compare(reference, TOKEN.findall(text))))
    for key, run in readers.items():
        if key in binaries:
            require(binary_info(binaries[key])["sha256"] == run["sha256"], f"{key} changed during run")
        run.update(scores=scores(run), output_sha256=digest(outputs[key]))
    return dict(module=MODULE, revision=REVISION, python=platform.python_version(),
                lxml=lxml.etree.__version__, libxml2=".".join(map(str, lxml.etree.LIBXML_VERSION)),
                page_columns=PAGE_COLUMNS, pages=pages, repaired_utf8=repaired,
                previous_exact_matches=overlap(pages, prior),
                columns=COLUMNS, readers=readers, bootstrap=intervals(readers))


def verify(result, repos=None):
    pages, readers = result["pages"], result["readers"]
    require(result["module"] == MODULE and result["revision"] == REVISION, "wrong module")
    require(result["page_columns"] == PAGE_COLUMNS and result["columns"] == COLUMNS, "wrong columns")
    require(len(pages) == 134 and manifest(pages) == MANIFEST, "unrecognized fixtures")
    require(set(result["repaired_utf8"]) <= {page[0] for page in pages}, "invalid repair IDs")
    require(result["previous_exact_matches"] == overlap(pages, previous_inputs(repos)), "overlap")
    require(set(readers) == set(VERSIONS), "expected all three readers")
    for name, run in readers.items():
        require(run["version"] == VERSIONS[name] and len(run["rows"]) == len(pages), name)
        require(re.fullmatch("[0-9a-f]{64}", run["output_sha256"]), f"{name} output digest")
        if name != "trafilatura":
            require(re.fullmatch("[0-9a-f]{64}", run["sha256"]), f"{name} binary digest")
        require(set(run["failures"]) <= {page[0] for page in pages}, f"{name} failure IDs")
        for (key, _, _, words), row in zip(pages, run["rows"], strict=True):
            require(all(type(n) is int and n >= 0 for n in [words, *row]), f"{name} invalid counts")
            tp, fp, fn, exact = row
            require(tp + fn == (max(1, words - 3) if words else 0), f"{name} wrong reference size")
            require(exact in (0, 1) and (not exact or fp + fn == 0), f"{name} exact flag")
            require(key not in run["failures"] or tp + fp == 0, f"{name} nonempty failure")
        require(scores(run) == run["scores"], f"{name} scores")
    require(intervals(readers) == result["bootstrap"], "paired intervals")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", nargs="?", type=Path, help="pinned test-pages directory")
    parser.add_argument("--spider", type=Path, default=Path("./spider"))
    parser.add_argument("--baseline", type=Path, default=Path("./spider-0.5.0"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", nargs="?", const=RESULTS, type=Path, metavar="RESULT")
    parser.add_argument("--check-prior", type=Path, nargs=2, metavar=("SCRAPINGHUB", "TRAFILATURA"))
    args = parser.parse_args()
    if args.verify:
        if args.corpus or args.output:
            parser.error("--verify reads a result file without --output or a corpus argument")
        result = json.loads(args.verify.read_text())
    else:
        if not args.corpus or args.check_prior:
            parser.error("provide the test-pages directory or use --verify")
        result = measure(args)
    verify(result, args.check_prior)
    if args.output:
        data = json.dumps(result, indent=2)
        data = re.sub(r"\[\s+(\d+),\s+(\d+),\s+(\d+),\s+([01])\s+\]", r"[\1, \2, \3, \4]", data)
        with args.output.open("x", encoding="utf-8") as out:
            out.write(data + "\n")
    for name, run in result["readers"].items():
        print(name, run["scores"])
    print("95% paired intervals", result["bootstrap"]["f1_differences"])
    print("Exact input matches", {key: len(ids) for key, ids in result["previous_exact_matches"].items()})


if __name__ == "__main__":
    main()
