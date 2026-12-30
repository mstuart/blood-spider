#!/usr/bin/env python3
"""Score Spider offline on the pinned Scrapinghub article extraction benchmark."""

import argparse
from collections import Counter
from difflib import SequenceMatcher
import gzip
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import platform
from random import Random
import re
from statistics import mean, quantiles
import subprocess
import tempfile

REVISION = "4a3bc979f76c0df73cb95fe272e2fc1b96f9f010"
DEV = "012345"
COLUMNS = ["matched", "extra", "missing", "exact"]
RESULTS = Path(__file__).with_name("results.json")
REVIEWED = RESULTS.with_name("reviewed.json")
FIRST_PASS = "e58e34ca8a6d3436086d06b4771c5ba8573fc39c"
REVIEW = dict(first_pass=FIRST_PASS, blind=False)
ARTICLE, MARKDOWN, TRAFILATURA = "article", "markdown", "trafilatura_live"
TOKEN = re.compile(r"\w+", re.IGNORECASE | re.MULTILINE | re.DOTALL)


def development(corpus):
    # The pinned reference is ordered by ID. Stop before reading test entries.
    with (corpus / "ground-truth.json").open(encoding="utf-8") as source:
        lines, count = [], 0
        for line in source:
            lines.append(line)
            count += line.rstrip() == "    },"
            if count == 65:
                break
    truth = json.loads("".join(lines).rstrip().removesuffix(",") + "}")
    if len(truth) != 65 or any(not re.fullmatch("[0-5][a-f0-9]{63}", key) for key in truth):
        raise ValueError("unexpected development IDs")
    return truth


def shingles(tokens):
    return Counter(tuple(tokens[i:i + 4]) for i in range(max(1, len(tokens) - 3)) if tokens)


def compare(reference, prediction):
    a, b = shingles(reference), shingles(prediction)
    tp = (a & b).total()
    return tp, b.total() - tp, a.total() - tp, int(reference == prediction)


def page_scores(tp, fp, fn):
    # Match evaluate.py's normalization before computing the two ratios.
    total = tp + fp + fn
    if not total:
        return None, None
    tp, fp, fn = tp / total, fp / total, fn / total
    return tp / (tp + fp) if tp + fp else None, tp / (tp + fn) if tp + fn else None


def harmonic(p, r):
    return 2 * p * r / (p + r) if p + r else 0.


def summarize(rows):
    ratios = [page_scores(tp, fp, fn) for tp, fp, fn, _ in rows]
    precision = mean([p for p, _ in ratios if p is not None] or [0.])
    recall = mean([r for _, r in ratios if r is not None] or [0.])
    f1 = harmonic(precision, recall)
    return dict(f1=f1, precision=precision, recall=recall,
                accuracy=mean(float(row[3]) for row in rows),
                empty=sum(tp + fp == 0 for tp, fp, fn, _ in rows))


def extract(binary, path, article=True):
    cmd = [binary, "article", path, "--text"] if article else [binary, "markdown", path]
    try:
        process = subprocess.run(cmd, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        return "", "timeout"
    if article and process.returncode == 1 and not process.stdout.strip():
        return "", "abstain"
    if process.returncode:
        return "", f"exit {process.returncode}"
    try:
        return process.stdout.decode("utf-8"), "ok"
    except UnicodeDecodeError:
        return "", "invalid UTF-8"


def diagnostic(key, status, reference, prediction, row):
    metrics = summarize([row])
    lines = [f"{key} {status}  F1 {metrics['f1']:.4f} P {metrics['precision']:.4f} "
             f"R {metrics['recall']:.4f}  expected {len(reference)} got {len(prediction)}"]
    for tag, i, j, k, m in SequenceMatcher(None, reference, prediction, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        for label, words, start, end in [("missing", reference, i, j), ("extra", prediction, k, m)]:
            if end > start:
                excerpt = " ".join(words[start:min(end, start + 40)])
                lines.append(f"  {label} [{start}:{end}] {excerpt}" + (" ..." if end - start > 40 else ""))
    return metrics["f1"], "\n".join(lines)


def git(corpus, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", corpus, *args])


def blob(corpus, name):
    # Read committed data directly. Never import or run the corpus's Python files.
    return git(corpus, "cat-file", "blob", f"{REVISION}:{name}")


def report(ids, rows, full, failures=None):
    pages = dict(zip(ids, rows, strict=True))
    splits = {"dev": [key for key in ids if key[0] in DEV]}
    if full:
        splits["test"] = [key for key in ids if key[0] not in DEV]
        splits["all"] = ids
    scores = {}
    for split, keys in splits.items():
        scores[split] = summarize([pages[key] for key in keys])
        if failures is not None:
            issues = [failures[key] for key in keys if key in failures]
            abstained = issues.count("abstain")
            scores[split].update(abstained=abstained, errors=len(issues) - abstained)
    return scores


def check_upstream(corpus, archive):
    # First entry per name in the pinned README is its most recent published score.
    published = {}
    for line in blob(corpus, "README.rst").decode().splitlines():
        if line.count("±") == 4:
            words = line.split()
            published.setdefault(words[0], words[-12::3])
    fields = ("f1", "precision", "recall", "accuracy")
    for name, run in archive.items():
        rounded = [f"{run['scores']['all'][field]:.3f}" for field in fields]
        expected = published["newspaper4k" if name == "newspaper" else name]
        if rounded != expected:
            raise ValueError(f"{name}: got {rounded}, expected {expected} from the upstream README")


def archived(corpus, references):
    for filename in git(corpus, "ls-tree", "--name-only", REVISION, "output/").decode().splitlines():
        if not filename.endswith(".json"):
            continue
        name = Path(filename).stem
        data = json.loads(blob(corpus, filename))
        version = ""
        if set(data) == {"output", "version"}:
            version, data = str(data["version"] or ""), data["output"]
        if data.keys() != references.keys():
            raise ValueError(f"prediction IDs differ for {name}")
        rows = [compare(reference, TOKEN.findall(data[key].get("articleBody") or ""))
                for key, reference in references.items()]
        scores = report(references, rows, True)
        yield name, dict(version=version, scores=scores, rows=rows)


def binary_info(binary):
    label = subprocess.check_output([binary, "--version"], text=True).strip()
    return dict(version=label, sha256=sha256(binary.read_bytes()).hexdigest())


def read_html(corpus, key, full):
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("invalid corpus ID")
    name = f"html/{key}.html.gz"
    compressed = blob(corpus, name) if full else (corpus / name).read_bytes()
    raw = gzip.decompress(compressed)
    html = raw.decode("utf-8", errors="replace")
    return html, html.encode() != raw


def digest(outputs):
    # Length prefixes disambiguate page boundaries in the complete UTF-8 output.
    h = sha256()
    for text in outputs:
        data = text.encode("utf-8")
        h.update(len(data).to_bytes(8, "big"))
        h.update(data)
    return h.hexdigest()


def measure(args):
    if git(args.corpus, "rev-parse", "HEAD").decode().strip() != REVISION:
        raise ValueError(f"expected corpus revision {REVISION}")
    truth = json.loads(blob(args.corpus, "ground-truth.json")) if args.full else development(args.corpus)
    references = {key: TOKEN.findall(truth[key].get("articleBody") or "") for key in sorted(truth)}
    binaries = {ARTICLE: args.spider.resolve()}
    if args.baseline:
        binaries[MARKDOWN] = args.baseline.resolve()
    live = {name: binary_info(path) for name, path in binaries.items()}
    if args.trafilatura:
        import trafilatura
        live[TRAFILATURA] = dict(version=trafilatura.__version__)
    for run in live.values():
        run.update(rows=[], failures={})
    outputs = {method: [] for method in live}
    diagnostics, repaired = [], []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.html"
        for key, reference in references.items():
            html, replaced = read_html(args.corpus, key, args.full)
            if replaced:
                repaired.append(key)
            path.write_bytes(html.encode())
            for method, run in live.items():
                if method == TRAFILATURA:
                    try:
                        output, status = trafilatura.extract(html, include_comments=False) or "", "ok"
                    except Exception as error:
                        output, status = "", type(error).__name__
                else:
                    output, status = extract(binaries[method], path, method == ARTICLE)
                if status != "ok":
                    run["failures"][key] = status
                outputs[method].append(output)
                prediction = TOKEN.findall(output)
                row = compare(reference, prediction)
                run["rows"].append(row)
                if args.diagnostics and method == ARTICLE:
                    diagnostics.append(diagnostic(key, status, reference, prediction, row))
    if args.diagnostics:
        args.diagnostics.write_text("\n\n".join(line for _, line in sorted(diagnostics)) + "\n", encoding="utf-8")
    for method, run in live.items():
        if method in binaries and binary_info(binaries[method])["sha256"] != run["sha256"]:
            raise ValueError(f"{method} executable changed during measurement")
        run["output_sha256"] = digest(outputs[method])
        run["scores"] = report(references, run["rows"], args.full, run["failures"])
    archive = dict(archived(args.corpus, references)) if args.full else {}
    result = dict(revision=REVISION, python=platform.python_version(), repaired_utf8=repaired,
                  ids=list(references), columns=COLUMNS, live=live, archived=archive)
    if args.full:
        result["bootstrap"] = paired_intervals(result)
    return result


def paired_intervals(result):
    """Paired page bootstrap for test F1 differences, using the saved counts."""
    methods = result["live"] | result["archived"]
    # rs_trafilatura leads the pinned README's open-source full-corpus table.
    targets = [name for name in (MARKDOWN, TRAFILATURA, "rs_trafilatura") if name in methods]
    test = [i for i, key in enumerate(result["ids"]) if key[0] not in DEV]
    ratios = {}
    for name in [ARTICLE] + targets:
        ratios[name] = [page_scores(*methods[name]["rows"][i][:3]) for i in test]

    def bootstrap_f1(pairs, indices):
        precision, recall = [], []
        for i in indices:
            p, r = pairs[i]
            if p is not None:
                precision.append(p)
            if r is not None:
                recall.append(r)
        p = fsum(precision) / len(precision) if precision else 0.
        r = fsum(recall) / len(recall) if recall else 0.
        return harmonic(p, r)

    seed, samples = 500, 10_000
    rng = Random(seed)
    deltas = {name: [] for name in targets}
    for _ in range(samples):
        indices = rng.choices(range(len(test)), k=len(test))
        article = bootstrap_f1(ratios[ARTICLE], indices)
        for name in targets:
            deltas[name].append(article - bootstrap_f1(ratios[name], indices))
    comparisons = {}
    for name, values in deltas.items():
        limits = quantiles(values, n=40, method="inclusive")
        delta = methods[ARTICLE]["scores"]["test"]["f1"] - methods[name]["scores"]["test"]["f1"]
        comparisons[name] = dict(delta=round(delta, 8), low=round(limits[0], 8), high=round(limits[-1], 8))
    return dict(seed=seed, samples=samples, test_f1_differences=comparisons)


def verify(result):
    """Validate scores and counts without a corpus checkout, binaries, or network."""
    def check(condition, reason):
        if not condition:
            raise ValueError(reason)

    # Cover case sensitivity, punctuation, duplicates, short texts, and exclusions.
    check(TOKEN.findall("Café, a-A_1!") == ["Café", "a", "A_1"], "tokenization")
    check(compare(["a"] * 6, ["a"] * 5) == (2, 0, 1, 0), "duplicate shingles")
    check(compare([], ["A", "B"]) == (0, 1, 0, 0), "short prediction")
    check(compare(["A"], ["A"]) == (1, 0, 0, 1), "short reference")
    tiny = summarize([(1, 0, 0, 1), (0, 0, 2, 0), (0, 0, 0, 1)])
    check(tiny == dict(precision=1, recall=0.5, f1=2 / 3, accuracy=2 / 3, empty=2), "macro averaging")

    ids, live, archive = result["ids"], result["live"], result["archived"]
    check(result["revision"] == REVISION and result["columns"] == COLUMNS, "revision or column mismatch")
    check(sha256("\n".join(ids).encode()).hexdigest() ==
          "ddec3603fbfd2ac0ee2dceac628f22453f62fe759b7ef8395addf51739f2d5bb", "unexpected page IDs")
    check(len(ids) == 181 and sum(key[0] in DEV for key in ids) == 65, "unexpected split")
    check(set(result["repaired_utf8"]) <= set(ids), "unexpected UTF-8 repair IDs")
    check(sha256("\n".join(sorted(archive)).encode()).hexdigest() ==
          "28aeec49f1e3772070d2437679bcae19a71e225055f3631cdb70f2b16a22a2b1", "unexpected archives")
    check(set(live) == {ARTICLE, MARKDOWN, TRAFILATURA}, "unexpected live runs")
    check(live[ARTICLE]["version"] == "spider 0.5.0" and live[MARKDOWN]["version"] == "spider 0.4.0"
          and live[TRAFILATURA]["version"] == "2.4.0", "unexpected versions")
    for method in (ARTICLE, MARKDOWN):
        check(re.fullmatch("[a-f0-9]{64}", live[method]["sha256"]), f"{method} binary digest")
    expected = None
    for name, run in (live | archive).items():
        rows = run["rows"]
        check(len(rows) == len(ids), f"missing pages in {name}")
        if name in live:
            check(re.fullmatch("[a-f0-9]{64}", run["output_sha256"]), f"{name} output digest")
        failures = run["failures"] if name in live else {}
        check(set(failures) <= set(ids), f"unexpected failure IDs in {name}")
        for key, row in zip(ids, rows):
            tp, fp, fn, exact = row
            check(all(type(n) is int and n >= 0 for n in row), f"bad counts for {name} {key}")
            check(exact in (0, 1) and (not exact or fp + fn == 0), f"exact mismatch for {name} {key}")
            check(key not in failures or tp + fp == 0, f"output on failure for {name} {key}")
        totals = [tp + fn for tp, _, fn, _ in rows]
        if expected is None:
            expected = totals
        check(totals == expected, f"inconsistent reference counts in {name}")
        check(report(ids, rows, True, run.get("failures")) == run["scores"], f"incorrect scores in {name}")
    check(paired_intervals(result) == result["bootstrap"], "incorrect paired intervals")


def verify_review(result, original):
    if result.get("review") != REVIEW:
        raise ValueError("missing post-review disclosure")
    if result["live"][ARTICLE]["sha256"] == original["live"][ARTICLE]["sha256"]:
        raise ValueError("reviewed reader must differ from the first pass")
    for key in ("revision", "ids", "columns", "repaired_utf8", "archived"):
        if original[key] != result[key]:
            raise ValueError(f"post-review {key} changed")
    for comparator in (MARKDOWN, TRAFILATURA):
        if original["live"][comparator] != result["live"][comparator]:
            raise ValueError(f"post-review {comparator} changed")


def display(result):
    split = "test" if result["archived"] else "dev"
    print(f"{'system':24} {'version':16} {'split':5} {'F1':>8} {'prec':>8} {'recall':>8} {'exact':>8} {'empty':>6}")
    methods = result["live"] | result["archived"]
    for name, run in sorted(methods.items(), key=lambda kv: -kv[1]["scores"][split]["f1"]):
        scores = run["scores"][split]
        print(f"{name:24} {run['version']:16} {split:5} {scores['f1']:8.5f} {scores['precision']:8.5f} "
              f"{scores['recall']:8.5f} {scores['accuracy']:8.5f} {scores['empty']:6}")
        if scores.get("errors") or scores.get("abstained"):
            print(f"  {scores['abstained']} abstentions, {scores['errors']} errors")
    if "bootstrap" in result:
        print("Test F1 differences (article minus comparator) with 95% paired intervals")
        for name, change in result["bootstrap"]["test_f1_differences"].items():
            print(f"{name:24} {change['delta']:+.5f} [{change['low']:+.5f}, {change['high']:+.5f}]")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", nargs="?", type=Path)
    parser.add_argument("--spider", type=Path, default=Path("./spider"))
    parser.add_argument("--baseline", type=Path, help="previous Spider executable to run in Markdown mode")
    parser.add_argument("--diagnostics", type=Path, help="local dev-only article token differences")
    parser.add_argument("--full", action="store_true", help="include held-out pages and archived predictions")
    parser.add_argument("--trafilatura", action="store_true", help="also run the installed Python library")
    parser.add_argument("--output", type=Path, help="write scores and page counts to a JSON file")
    parser.add_argument("--verify", action="store_true", help="check committed results offline")
    parser.add_argument("--reviewed", action="store_true", help="measure or verify the post-review reader")
    args = parser.parse_args()
    if args.verify:
        original = json.loads(RESULTS.read_text(encoding="utf-8"))
        if args.reviewed:
            reviewed = json.loads(REVIEWED.read_text(encoding="utf-8"))
            verify_review(reviewed, original)
            verify(reviewed)
        else:
            verify(original)
        print("Verified post-review article results" if args.reviewed else "Verified first-pass article results")
        return
    if not args.corpus or (args.full and (not args.baseline or args.diagnostics)):
        parser.error("provide a corpus path, and use --full with --baseline and without --diagnostics")
    if args.reviewed and not args.full:
        parser.error("use --reviewed with --full")
    if args.output and args.output.resolve() == RESULTS.resolve():
        parser.error("preserve the first-pass results and write to a separate file")
    result = measure(args)
    if args.reviewed:
        result["review"] = REVIEW
        print("Post-review comparison on the original split. The 116 test IDs are no longer blind.")
    display(result)
    if args.output:
        data = json.dumps(result, indent=2)
        # One line per four-count row keeps the evidence readable in a diff.
        data = re.sub(r"\[\s+(\d+),\s+(\d+),\s+(\d+),\s+([01])\s+\]", r"[\1, \2, \3, \4]", data)
        args.output.write_text(data + "\n", encoding="utf-8")
    if args.full:
        check_upstream(args.corpus, result["archived"])
        print(f"Matched published metrics for {len(result['archived'])} archived outputs")


if __name__ == "__main__":
    main()
