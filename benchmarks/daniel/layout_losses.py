"""Replay changed prose pages and count missing reference spans."""

import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prose
from audit_sites import digest, ngrams, reference, require, source, tokens
from preview_losses import contains
from webmain.run import counts, plain


def profile(paragraphs, titles, before, after):
    first, *later = paragraphs
    lost = contains(before, first) and not contains(after, first)
    old = {i for i, words in enumerate(later) if contains(before, words)}
    new = {i for i, words in enumerate(later) if contains(after, words)}
    row = {
        "changed_pages": 1,
        "first_lost": int(lost),
        "first_lost_matching_title": int(lost and any(contains(title, first) for title in titles)),
        "later_total": len(later),
        "later_matched_before": len(old),
        "later_lost": len(old - new),
        "later_gained": len(new - old),
        "pages_gaining_later": int(bool(new - old)),
    }
    # Remove the first paragraph only from the reference. Count lost
    # occurrences separately so gains elsewhere cannot cancel a loss.
    rest = [word for para in later for word in para]
    for n in (1, 4):
        matched = ngrams(rest, n) & ngrams(before, n)
        row[f"later_lost_{n}grams"] = sum((matched - ngrams(after, n)).values())
    return row


def replay(binary, path, mode, engine, gold, expected):
    run = subprocess.run([binary, "prose", path, *prose.MODES[mode]], capture_output=True,
                         check=True, timeout=prose.first.TIMEOUT)
    text = run.stdout.decode()
    require(text.strip() and counts(gold, text, "ok", engine) == expected, "output changed")
    return tokens(plain(text, engine) if engine else text)


def lost_occurrences(gold, before, after):
    # Count each sequence independently. New matches elsewhere cannot
    # hide the loss of a different phrase or an additional occurrence.
    result = {"changed_pages": 1}
    for n in range(1, 5):
        hits = ngrams(gold, n) & ngrams(before, n)
        lost = (hits - ngrams(after, n)).total()
        result[f"lost_{n}grams"] = lost
        result[f"pages_losing_{n}grams"] = int(lost > 0)
    return result


def analyze(archive, binaries, padding=False):
    from lxml.html import HTMLParser, fromstring

    engine = prose.projection()
    data, baseline = prose.dev.baseline()
    cohort = data["retained"]
    reports = []
    names = ("layouts44.json", "layouts45.json") if padding else ("layouts40.json", "layouts41.json")
    for name in names:
        report = json.loads((HERE / name).read_bytes(), object_pairs_hook=prose.first.unique)
        prose.verify(report, cohort, baseline)
        reports.append(report["rows"])
    before, after = reports
    changed = {key for key in cohort if before[key] != after[key]}
    totals = {mode: Counter() for mode in prose.MODES}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for name, language, raw, label in source(archive):
            key = digest(name)
            if key not in changed:
                continue
            changed.remove(key)
            gold = reference(label)
            lang, _, body, ref, size = cohort[key]
            require((lang, body, ref, size) == (language, digest(raw), digest(label), len(gold)),
                    "input changed")
            paragraphs = [tokens(html.unescape(s)) for s in re.findall(r"<p>([^<>]*)</p>", label)]
            paragraphs = [words for words in paragraphs if words]
            require([w for para in paragraphs for w in para] == gold, "reference changed")
            tree = fromstring(raw.encode(), parser=HTMLParser(encoding="utf-8", no_network=True))
            titles = [tokens(" ".join(node.itertext())) for node in tree.iter("title")]
            path.write_bytes(raw.encode())
            for mode in prose.MODES:
                if before[key][mode] == after[key][mode]:
                    continue
                md = engine if mode == "markdown" else None
                old, new = [replay(binary, path, mode, md, gold, rows[key][mode])
                            for binary, rows in zip(binaries, reports, strict=True)]
                if padding:
                    totals[mode].update(lost_occurrences(gold, old, new))
                else:
                    totals[mode].update(profile(paragraphs, titles, old, new))
    require(not changed, "missing changed page")
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("archive", "before", "after"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--padding", action="store_true",
                        help="check 0.44 vs. 0.45 on the full reference instead of 0.40 vs. 0.41")
    args = parser.parse_args()
    paths = [p.resolve(strict=True) for p in (args.before, args.after)]
    print(json.dumps(analyze(args.archive, paths, args.padding), indent=2))
