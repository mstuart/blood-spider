#!/usr/bin/env python3
"""Compare the Spider 0.6.0 article reader on two previously reviewed corpora."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from math import fsum
from pathlib import Path
import platform
from random import Random
import re
from statistics import quantiles
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
from articles import run as articles
from snippets import run as snippets

SPIDER, TRAF = articles.ARTICLE, articles.TRAFILATURA
RESULTS = HERE / "results.json"
PINS = {
    "articles": "ff31154967028095c4bf40440c8cd6549b7a63cef8fc31a2587daa40866c782c",
    "snippets": "5e6af586de826fc7502e34d802a48e804549571eb5b813be8ac672fd9852c440",
}
READERS = BASE / "snippets/readers/comparisons.json"
READERS_SHA = "1e8a119c81e3a50112dad37eb5109a97f5d93a1c772cdb3d0b2884d333546a6d"
SOURCES = ("benchmarks/articles/run.py", "benchmarks/snippets/run.py",
           "benchmarks/articles/requirements.txt", "src/article.blood")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest()


def fingerprint(data):
    return digest(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())


def pinned(path, expected):
    raw = path.read_bytes()
    check(digest(raw) == expected, f"archive changed: {path}")
    return json.loads(raw)


def baseline(name):
    return pinned(BASE / name / "reviewed.json", PINS[name])


def inputs(name, repo):
    if name == "articles":
        truth = articles.blob(repo, "ground-truth.json")
        labels = json.loads(truth)
        ids = sorted(labels)
        check(ids == baseline(name)["ids"], "changed article IDs")
        pages = [(labels[key], *articles.read_html(repo, key, True)) for key in ids]
        info = dict(revision=articles.REVISION, columns=articles.COLUMNS, ids=ids,
                    labels_sha256=digest(truth), repaired_utf8=[key for key, (_, _, repair)
                                                              in zip(ids, pages, strict=True) if repair])
        check(info["repaired_utf8"] == baseline(name)["repaired_utf8"], "unexpected encoding repair")
    else:
        from trafilatura.utils import decode_file

        truth = articles.git(repo, "cat-file", "blob", f"{snippets.REVISION}:tests/evaldata.json")
        ids = [digest(url.encode()) for url in sorted(json.loads(truth))]
        pages = []
        for item, raw in snippets.corpus_pages(repo):
            html = decode_file(raw)
            pages.append((item, html, html.encode() != raw))
        info = dict(revision=snippets.REVISION, corpus_sha256=snippets.CORPUS_SHA,
                    columns=snippets.COLUMNS, ids=ids, labels_sha256=digest(truth),
                    languages=[item["lang"] for item, _, _ in pages],
                    transcoded=[i for i, (_, _, changed) in enumerate(pages) if changed])
        for key in ("transcoded", "languages"):
            check(info[key] == baseline(name)[key], f"unexpected snippet {key}")
    info["input_sha256"] = [digest(html.encode()) for _, html, _ in pages]
    return info, pages


# Fingerprints cover the ordered IDs, labels, UTF-8 input digests, corpus
# revision, column definitions, and encoding decisions for every page.
INPUT_PINS = {
    "articles": "5f6079b66f4d0d2078d86b20daeabd6998a76411100f884054bc3c41a078c7e1",
    "snippets": "ef68d4b39b5bae48babba826f112a13bff65f93a72c36b4950aeea581625c05d",
}


def article_interval(current, other):
    # The earlier harness samples only 116 IDs. Use its scoring rules on
    # all 181 IDs, including the pages previously reserved for development.
    def sample_f1(ratios, indices):
        ps, rs = [], []
        for i in indices:
            p, r = ratios[i]
            if p is not None:
                ps.append(p)
            if r is not None:
                rs.append(r)
        return articles.harmonic(fsum(ps) / len(ps) if ps else 0., fsum(rs) / len(rs) if rs else 0.)

    a, b = [[articles.page_scores(*row[:3]) for row in run["rows"]] for run in (current, other)]
    seed, samples = 500, 10000
    rng = Random(seed)
    deltas = []
    for _ in range(samples):
        indices = rng.choices(range(len(a)), k=len(a))
        deltas.append(sample_f1(a, indices) - sample_f1(b, indices))
    bounds = quantiles(deltas, n=40, method="inclusive")
    delta = current["scores"]["all"]["f1"] - other["scores"]["all"]["f1"]
    return dict(seed=seed, samples=samples, delta=round(delta, 8),
                low=round(bounds[0], 8), high=round(bounds[-1], 8))


def summary(name, rows, statuses):
    if name == "snippets":
        return snippets.summarize(rows, statuses)
    return dict(articles.summarize(rows), pages=len(rows), abstained=statuses.count("abstain"),
                errors=sum(s not in ("ok", "abstain", "empty") for s in statuses))


def comparisons(name, live, older):
    current = live[SPIDER]
    result = {}
    for key, run in (("previous", older), ("trafilatura", live[TRAF])):
        result[key] = (article_interval(current, run) if name == "articles"
                       else snippets.paired_interval({SPIDER: current, TRAF: run}))
    return result


def previous(name, old):
    run = old["live"][SPIDER]
    scores = dict(run["scores"]["all"], pages=len(run["rows"]))
    return dict(archive_sha256=PINS[name], version=run["version"], sha256=run["sha256"],
                output_sha256=run["output_sha256"], scores={"all": scores})


def historical():
    archive = pinned(READERS, READERS_SHA)
    check(archive["reference_sha256"] == PINS["snippets"], "Readability reference")
    result = {}
    for reader, run in archive["extra_readers"].items():
        check(len(run["rows"]) == len(run["status"]) == 1018, "Readability coverage")
        scores = snippets.summarize(run["rows"], run["status"])
        check(scores == run["scores"]["all"], "Readability archive totals")
        result[reader] = dict(output_sha256=run["output_sha256"], scores={"all": scores})
    return dict(archive_sha256=READERS_SHA, readers=result)


def checked_versions():
    requirements = (BASE / "articles/requirements.txt").read_text().splitlines()
    for line in requirements:
        package, pin = line.split("==")
        check(version(package) == pin, f"install {line} from benchmarks/articles/requirements.txt")


def outcomes(binary, path, html, name):
    import trafilatura

    path.write_bytes(html.encode())
    yield SPIDER, *articles.extract(binary, path)
    try:
        if name == "articles":
            text = trafilatura.extract(html, include_comments=False)
        else:
            text = trafilatura.extract(html, fast=False, include_comments=False,
                                       include_tables=True, include_formatting=False)
    except Exception as exc:
        yield TRAF, "", type(exc).__name__
    else:
        yield TRAF, text or "", "abstain" if text is None else "ok"


def measure(name, repo, binary, info):
    from trafilatura.utils import normalize_unicode, remove_control_characters

    data, pages = inputs(name, repo)
    check(fingerprint(data) == INPUT_PINS[name], f"{name} source drift")
    live = {SPIDER: dict(info), TRAF: dict(version=version("trafilatura"))}
    outputs = {key: [] for key in live}
    for run in live.values():
        run.update(rows=[], status=[], digests=[])
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.html"
        for label, html, _ in pages:
            for method, text, status in outcomes(binary, path, html, name):
                outputs[method].append(text)
                run = live[method]
                if name == "articles":
                    row = list(articles.compare(articles.TOKEN.findall(label.get("articleBody") or ""),
                                                articles.TOKEN.findall(text)))
                    canonical = text
                else:
                    canonical = normalize_unicode(remove_control_characters(text))
                    row = snippets.count(label, canonical)
                run["rows"].append(row)
                run["status"].append("empty" if status == "ok" and not canonical.strip() else status)
                run["digests"].append(digest(text.encode()))
    for method, run in live.items():
        run["output_sha256"] = articles.digest(outputs[method])
        if name == "articles":
            run["failures"] = {k: s for k, s in zip(data["ids"], run["status"], strict=True) if s != "ok"}
        run["scores"] = {"all": summary(name, run["rows"], run["status"])}
        run["evidence_sha256"] = fingerprint(run)
    old = baseline(name)
    data.update(live=live, previous=previous(name, old), comparison=comparisons(name, live, old["live"][SPIDER]))
    if name == "snippets":
        data["historical"] = historical()
    return data


def valid_digest(value):
    return isinstance(value, str) and bool(re.fullmatch("[a-f0-9]{64}", value))


def verify_run(name, method, data, old):
    run = data["live"][method]
    check(run["version"] == ("spider 0.6.0" if method == SPIDER else "2.4.0"), f"{method} version")
    if method == SPIDER:
        check(valid_digest(run["sha256"]), "binary digest")
    check(valid_digest(run["output_sha256"]), "reader digest")
    check(run["evidence_sha256"] == fingerprint({k: v for k, v in run.items() if k != "evidence_sha256"}),
          f"{name} {method} evidence changed")
    rows, statuses = run["rows"], run["status"]
    failures = {}
    for key, row, status, sha, ref in zip(data["ids"], rows, statuses, run["digests"],
                                           old["live"][SPIDER]["rows"], strict=True):
        check(valid_digest(sha), f"invalid digest for {key}")
        check(len(row) == 4 and all(type(i) is int and i >= 0 for i in row), f"bad counts for {key}")
        tp, fp, fn, fourth = row
        check(tp + fn == ref[0] + ref[2], f"positive count mismatch for {key}")
        if name == "articles":
            check(fourth in (0, 1) and (fourth == 0 or fp + fn == 0), f"bad exact flag for {key}")
        else:
            check(fp + fourth == ref[1] + ref[3], f"negative count mismatch for {key}")
        check(isinstance(status, str) and status, f"missing status for {key}")
        if status != "ok":
            failures[key] = status
            check(tp + fp == 0, f"matches on missing output for {key}")
            if status != "empty":
                check(sha == digest(b""), f"nonempty failed output for {key}")
        else:
            check(sha != digest(b""), f"missing successful output for {key}")
    if name == "articles":
        check(failures == run["failures"], f"{method} failure map")
    check(run["scores"] == {"all": summary(name, rows, statuses)}, f"wrong {method} scores")


def verify(result):
    check(result["blind"] is False and result["schema"] == 1, "review disclosure or schema")
    check(set(result["sources"]) == set(SOURCES) and all(map(valid_digest, result["sources"].values())),
          "source fingerprints")
    for path in SOURCES:
        if path != "src/article.blood":
            check(digest((BASE.parent / path).read_bytes()) == result["sources"][path], f"changed scorer {path}")
    for name in PINS:
        old = baseline(name)
        data = result[name]
        manifest = {k: v for k, v in data.items() if k not in ("live", "previous", "comparison", "historical")}
        check(fingerprint(manifest) == INPUT_PINS[name], f"{name} input pin")
        check(data["previous"] == previous(name, old), f"{name} archive mismatch")
        if name == "snippets":
            check(data["historical"] == historical(), "Readability history")
        check(set(data["live"]) == {SPIDER, TRAF}, f"{name} reader set")
        for method in data["live"]:
            verify_run(name, method, data, old)
        check(data["comparison"] == comparisons(name, data["live"], old["live"][SPIDER]),
              f"{name} paired intervals")
    check(result["articles"]["live"][SPIDER]["sha256"] == result["snippets"]["live"][SPIDER]["sha256"],
          "different Spider binaries")


def display(result):
    for name in PINS:
        task = result[name]
        print(name)
        for label, run in (task["live"] | {"previous": task["previous"]}).items():
            print(label, run["scores"]["all"])
        for label, interval in task["comparison"].items():
            print(f"Spider 0.6.0 minus {label}", interval)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="check saved counts, scores and intervals offline")
    parser.add_argument("--input", type=Path, help="verify another report")
    parser.add_argument("--articles", type=Path, help="Scrapinghub benchmark Git repository")
    parser.add_argument("--snippets", type=Path, help="Trafilatura Git repository")
    parser.add_argument("--spider", type=Path, help="Spider 0.6.0 binary (defaults to ./spider)")
    parser.add_argument("--output", type=Path, help="save new evidence to a separate file")
    args = parser.parse_args()
    if args.verify:
        if args.articles or args.snippets or args.output or args.spider:
            parser.error("--verify takes only --input FILE")
        result = json.loads((args.input or RESULTS).read_bytes())
        verify(result)
        print("Verified article and snippet evidence, scores and paired intervals")
    else:
        if not args.articles or not args.snippets or args.input:
            parser.error("provide --articles DIR and --snippets DIR, or use --verify")
        binary = (args.spider or Path("./spider")).resolve()
        if args.output and args.output.resolve() in {RESULTS.resolve(), articles.REVIEWED, articles.RESULTS,
                                                    snippets.REVIEWED, snippets.RESULTS, READERS, binary}:
            parser.error("choose a separate file to preserve the benchmark evidence and executable")
        checked_versions()
        info = articles.binary_info(binary)
        check(info["version"] == "spider 0.6.0", "expected spider 0.6.0")
        result = dict(schema=1, blind=False, python=platform.python_version(),
                      sources={path: digest((BASE.parent / path).read_bytes()) for path in SOURCES})
        for name in PINS:
            print(f"Measuring {name}", flush=True)
            result[name] = measure(name, getattr(args, name), binary, info)
            check(articles.binary_info(binary) == info, "Spider changed during measurement")
        if args.output:
            data = json.dumps(result, indent=2)
            data = re.sub(r"\[\s+(\d+),\s+(\d+),\s+(\d+),\s+(\d+)\s+\]", r"[\1, \2, \3, \4]", data)
            args.output.write_text(data + "\n", encoding="utf-8")
    display(result)


if __name__ == "__main__":
    main()
