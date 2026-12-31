"""Count missing reference spans on changed DAnIEL development pages.

Use --changes with compare.py's JSON output. Supply --reports with the two
development reports to also check the exact article text digests. No page
or token strings are written to the report.
"""

import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import html
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment as e
from audit_sites import ngrams, tokens
from experiment import digest, require


def read_json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=e.unique)


def read_article(binary, path):
    def invoke(*flags):
        result = subprocess.run([binary, "article", path, *flags], capture_output=True, timeout=e.TIMEOUT)
        require(result.returncode == 0, "expected successful article")
        return result.stdout.decode()

    text = invoke(*e.FLAGS)
    article = json.loads(invoke("--large-file"), object_pairs_hook=e.unique)
    require(text == article["text"] + "\n" and text.strip(), "text and JSON readers disagree")
    return text, article["title"]


def dropped_runs(before, after):
    """Locate whole removed lines without matching a common word to a different line."""
    kept = [line for line in after.splitlines() if line.strip()]
    runs, current = [], []
    pos = 0
    for line in before.splitlines():
        if not line.strip():
            continue
        if pos < len(kept) and line == kept[pos]:
            pos += 1
            if current:
                runs.append(current)
                current = []
        else:
            current.append(line)
    require(pos == len(kept), "this diagnostic expects line deletions only")
    if current:
        runs.append(current)
    return runs


def contains(words, phrase):
    n = len(phrase)
    return bool(n) and any(words[i:i+n] == phrase for i in range(len(words) - n + 1))


def linked_items(raw):
    # Check each deleted line against a separate parser. Use only direct
    # children of marked lists, and require a link in the same item.
    from lxml.html import HTMLParser, fromstring

    def markers(node):
        return set((node.get("id", "") + " " + node.get("class", "")).casefold().split())

    tree = fromstring(raw.encode(), parser=HTMLParser(encoding="utf-8", no_network=True))
    items = []
    for container in tree.iter("ul", "ol", "div", "section"):
        if not markers(container) & {"news-list", "newslist"}:
            continue
        for child in container:
            if markers(child) & {"news-item", "newsitem"} and child.xpath(".//a[normalize-space(@href)]"):
                items.append(tokens(" ".join(child.itertext())))
    return items


def profile(label, before, after, frequency):
    gold = e.audit.reference(label)
    old, new = tokens(before[0]), tokens(after[0])
    runs = dropped_runs(before[0], after[0])
    removed = [tuple(tokens(line)) for run in runs for line in run if tokens(line)]
    longest = max((SequenceMatcher(None, tokens(" ".join(run)), gold, autojunk=False)
                   .find_longest_match().size for run in runs), default=0)
    lost = (Counter(gold) & Counter(old)) - Counter(new)
    require(Counter(new) + Counter(w for line in removed for w in line) == Counter(old),
            "line boundaries changed tokenization")
    paras = [html.unescape(s) for s in re.findall(r"<p>([^<>]*)</p>", label)]
    sentences = [s for para in paras for s in re.split(r"(?<=[.!?…])\s+", para)]
    row = {
        "removed_lines": len(removed),
        "removed_tokens": len(old) - len(new),
        "longest_removed_match": longest,
        "lost_words": sum(lost.values()),
        "lost_extras": len(old) - len(new) - sum(lost.values()),
        "lost_words_absent": sum(n for word, n in lost.items() if word not in new),
        "lost_rare": sum(n for word, n in lost.items() if frequency[word] <= 2),
        "lost_rare_absent": sum(n for w, n in lost.items() if frequency[w] <= 2 and w not in new),
        "same_nonempty_title": int(bool(before[1].strip()) and before[1] == after[1]),
        "title_in_reference": int(contains(gold, tokens(after[1]))),
    }
    for n in (2, 3, 4):
        gone = (ngrams(gold, n) & ngrams(old, n)) - ngrams(new, n)
        row[f"lost_{n}grams"] = sum(gone.values())
    for key, spans in [("paragraphs", paras), ("sentence_fragments", sentences)]:
        phrases = [tokens(s) for s in spans]
        present = [phrase for phrase in phrases if contains(old, phrase)]
        row[key + "_before"] = len(present)
        row[key + "_lost"] = sum(not contains(new, phrase) for phrase in present)
    return row, removed


def analyze(args):
    comparison = read_json(args.changes)
    changed = comparison["changes"]
    cohort = e.select()["retained"]
    require(changed and changed.keys() <= cohort.keys(), "unknown or empty change set")
    languages = {cohort[k][0] for k in changed}
    pages, frequency, sizes = {}, defaultdict(Counter), Counter()
    for name, language, raw, label in e.audit.source(args.archive):
        key = digest(name)
        if key not in cohort or language not in languages:
            continue
        lang, _, body, ref, size = cohort[key]
        gold = e.audit.reference(label)
        require((lang, body, ref, size) == (language, digest(raw), digest(label), len(gold)),
                "input drift")
        sizes[language] += 1
        frequency[language].update(set(gold))
        if key in changed:
            pages[key] = raw, label
    require(pages.keys() == changed.keys(), "missing page")
    paths = [path.resolve(strict=True) for path in (args.before, args.after)]
    binaries = [digest(path.read_bytes()) for path in paths]
    versions = [subprocess.check_output([path, "--version"], timeout=10, text=True).strip()
                for path in paths]
    if args.reports:
        frozen = read_json(e.HERE / "results.json")["rows"]
        reports = [read_json(p) for p in args.reports]
        require([r["version"] for r in reports] == [comparison["before"], comparison["after"]],
                "report versions disagree")
    rows, removed, seen = {}, {}, Counter()
    with TemporaryDirectory() as tmp:
        page = Path(tmp) / "page.html"
        for key, (raw, label) in sorted(pages.items()):
            page.write_bytes(raw.encode())
            old, new = [read_article(binary, page) for binary in paths]
            gold = e.audit.reference(label)
            a, b = [e.counts(gold, text, "ok") for text, _ in (old, new)]
            if args.reports:
                require([a, b] == [r["changes"].get(key, frozen[key]["candidate"]) for r in reports],
                        "saved output digest or counts changed")
            lang, site = cohort[key][:2]
            row, lines = profile(label, old, new, frequency[lang])
            require(changed[key] == dict(
                language=lang, site=site, word=[e.f1(v, len(gold), 1) for v in (a, b)],
                four=[e.f1(v, len(gold), 4) for v in (a, b)], status=["ok", "ok"],
                matched_delta=-row["lost_words"], extra_delta=-row["lost_extras"]),
                "changed-page scores or counts disagree")
            items = linked_items(raw)
            outside = [line for line in lines if not any(contains(item, list(line)) for item in items)]
            row["lines_in_linked_items"] = len(lines) - len(outside)
            row["unmatched_single_token_lines"] = sum(len(line) == 1 for line in outside)
            row["longest_unmatched_line"] = max(map(len, outside), default=0)
            rows[key] = row
            removed[key] = [(site, line) for line in lines]
            seen.update(set(removed[key]))
    require(binaries == [digest(p.read_bytes()) for p in paths], "binary changed")
    totals = Counter()
    for key, row in rows.items():
        row["lines_on_multiple_pages"] = sum(seen[line] > 1 for line in removed[key])
        totals.update(row)
    for key in ("longest_removed_match", "longest_unmatched_line"):
        totals[key] = max(r[key] for r in rows.values())
    totals["pages"] = len(rows)
    totals["pages_losing_words"] = sum(r["lost_words"] > 0 for r in rows.values())
    return dict(versions=versions, binary_sha256=binaries, reference_pages=sizes,
                checked_output_hashes=bool(args.reports), totals=totals, pages=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("archive", "changes", "before", "after"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--reports", type=Path, nargs=2, metavar=("OLD", "NEW"))
    print(json.dumps(analyze(parser.parse_args()), indent=2))
