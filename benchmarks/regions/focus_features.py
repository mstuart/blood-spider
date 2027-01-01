"""Build the numeric training matrix with the pinned region audit environment.

    "$py" -IB benchmarks/regions/focus_features.py --full "$src" --output "$tmp/fit.jsonl"

Each line contains a site group, a binary label, run and reference token counts,
and 88 integer features. Keep this intermediate file outside the repository.
"""

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from webmain.run import require, tokens

ROW_COUNT = 133_736
FEATURES = 88
MATRIX_SHA256 = "796d60c2c1a6dd7666054b71ebc594f1f9474b8dd80c1f88f859cae0ff0d3603"
IGNORE = set("head noscript script template style svg canvas iframe select textarea option".split())

# Feature order is part of the interface with the native reader.
GROUPS = tuple(
    set(names.split())
    for names in (
        "a", "nav footer", "header", "aside", "h1", "h2 h3 h4 h5 h6", "li dt dd",
        "td th", "p pre blockquote", "form button", "article", "main", "code",
        "figure figcaption", "strong b",
    )
)
MARKS = tuple(
    words.split()
    for words in (
        "main content entry article story post body text detail topic message comment answer review thread",
        "menu foot nav head logo share social bread sidebar widget toolbar search author cookie copyright comment-form",
        "related recommend popular latest promo subscribe advert banner suggest more- read-next",
    )
)


def rows(raw):
    """Yield text runs and layout features in document order. Sizes are UTF-8 bytes."""
    import screen

    lines = []
    sums = [[0] * 5]
    first_heading = -1

    def walk(node, flags, depth, parent):
        nonlocal first_heading
        if (not isinstance(node.tag, str) or node.tag in IGNORE or "hidden" in node.attrib
                or node.get("aria-hidden") == "true"):
            return
        attributes = " ".join(node.get(k, "") for k in ("id", "class", "role")).lower()
        inherited = [int(flag or node.tag in tags) for flag, tags in zip(flags, GROUPS)]
        for flag, marks in zip(flags[len(GROUPS):], MARKS):
            inherited.append(int(flag or any(mark in attributes for mark in marks)))
        if node.tag == "h1" and first_heading < 0:
            first_heading = len(lines)

        # The end offset becomes known only after the last descendant.
        span = [parent, len(lines), 0]

        def emit(text):
            if not text or not (text := text.strip()):
                return
            size = len(text.encode())
            linked = inherited[0]
            lines.append((inherited, depth, size, span, text))
            part = (size, linked * size, int(size >= 80 and not linked), int(size <= 16), linked)
            sums.append([a + b for a, b in zip(sums[-1], part)])

        emit(node.text)
        for child in node:
            walk(child, inherited, depth + 1, span)
            emit(child.tail)
        span[2] = len(lines)

    walk(screen.parse(raw), [0] * (len(GROUPS) + len(MARKS)), 0, None)
    count = len(lines)
    total = max(1, sums[-1][0])
    peak = max(range(count), key=lambda i: lines[i][2] * (1 - lines[i][0][0]), default=0)

    def area(start, end):
        mass, linked, longs, shorts, links = [v - u for v, u in zip(sums[end], sums[start])]
        n = end - start
        return [
            n, mass, mass * 1000 // total, linked * 100 // max(mass, 1),
            links * 100 // n, mass // n, longs, shorts * 100 // n,
        ]

    for i, (flags, depth, size, span, text) in enumerate(lines):
        before = sums[i][0]
        features = flags + [
            depth, size, min(512, size) * 100 // min(512, total), i, count - i - 1,
            i * 100 // count, before, total - before - size, before * 100 // total,
            abs(i - peak), int(i < peak), int(first_heading != -1), int(i < first_heading),
            abs(i - first_heading) if first_heading >= 0 else 10_000,
        ]
        features += area(0, count)
        for radius in (4, 20):
            features += area(max(0, i - radius), min(count, i + radius + 1))
        for minimum in (0, 4, 16, 64):
            while span[0] is not None and span[2] - span[1] < minimum:
                span = span[0]
            features += area(span[1], span[2])
        yield text, features


def labels(runs, gold):
    """Align runs to gold tokens. A matching phrase can cross a markup boundary."""
    pieces = [tokens(text) for text, _ in runs]
    words = [word for piece in pieces for word in piece]
    singles = set(gold)
    pairs = set(zip(gold, gold[1:]))
    triples = set(zip(gold, gold[1:], gold[2:]))
    start = 0
    for piece in pieces:
        if not piece:
            yield None
            continue
        score = 0
        for i in range(start, start + len(piece)):
            if words[i] not in singles:
                continue
            if any(tuple(words[j:j + 3]) in triples for j in range(max(0, i - 2), i + 1)):
                score += 1
            elif any(tuple(words[j:j + 2]) in pairs for j in range(max(0, i - 1), i + 1)):
                score += 0.55
            else:
                score += 0.12
        start += len(piece)
        yield int(score / len(piece) >= 0.5)


def examples(records):
    for _, site, clean, gold in records:
        runs = list(rows(clean))
        for (text, features), label in zip(runs, labels(runs, gold), strict=True):
            if label is not None:
                yield [int(site[:6], 16) % 5, label, len(tokens(text)), len(gold), *features]


def build(full, output):
    import training

    digest = sha256()
    count = 0
    with output.open("xb") as out:
        for row in examples(training.records(full)):
            require(len(row) == 4 + FEATURES, "wrong feature count")
            line = (json.dumps(row, separators=(",", ":")) + "\n").encode()
            digest.update(line)
            out.write(line)
            count += 1
    require(count == ROW_COUNT and digest.hexdigest() == MATRIX_SHA256, "training matrix changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--full", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.full, args.output)
