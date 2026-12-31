"""Describe archived abstentions and probe a local reader with invented pages."""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import MANIFEST, articles, selection, verify


def abstentions():
    pages = selection("holdout")
    data = json.loads(MANIFEST.with_name("holdout.json").read_bytes())
    verify(data, "holdout", pages)
    readers = data["readers"]
    groups = defaultdict(list)
    for page, native, peer in zip(
        pages.values(), readers["spider"]["rows"], readers["trafilatura"]["rows"], strict=True
    ):
        if native[4] == "abstain":
            groups[page[0]].append((page[-1], peer[:4]))
    for number, group in enumerate(groups.values(), 1):
        lengths, rows = zip(*group)
        peer = articles.summarize(rows)
        print(
            f"Domain {number}, {len(rows)} abstentions, {min(lengths)}–{max(lengths)} tokens, "
            f"Trafilatura precision {peer['precision']:.4f}, recall {peer['recall']:.4f}"
        )


def probes():
    first = "A new footpath connects the school to the public library across the canal."
    second = "Crews will finish the final stretch before children return for the autumn term."
    body = f"<h1>Canal path</h1><p>{first}</p><p>{second}</p>"
    target = f"{first}\n\n{second}"
    control = "<p>Send this story to a friend or choose a service to share your favorite links.</p>"
    yield "plain article", f"<article>{body}</article>", target
    yield "short story", "<article><p>The path opens today.</p></article>", "The path opens today."
    for marker in ("layout-with-footer", "story sharing-enabled"):
        wrapper = f"<div class='{marker}'><article>{body}</article></div>"
        yield marker, wrapper, target
    yield "sharing widget", f"<div class='sharing-controls'>{control}{control}</div>", ""
    yield "footer", f"<footer>{body}</footer>", ""
    yield "navigation", f"<nav>{body}</nav>", ""
    yield "comments", f"<div class='comments'>{body}</div>", ""
    yield "two peer stories", f"<article>{body}</article><article>{body}</article>", ""
    yield "story and controls", f"<article>{body}<div role='toolbar'>{control}</div></article>", target


def probe(binary):
    print(articles.binary_info(binary))
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.html"
        for name, markup, target in probes():
            path.write_text(markup, encoding="utf-8")
            text, status = articles.extract(binary, path)
            if status not in ("ok", "abstain"):
                raise RuntimeError(f"{name}: {status}")
            if text.strip() == target:
                outcome = "match"
            elif not text.strip():
                outcome = "miss"
            elif not target:
                outcome = "false positive"
            else:
                outcome = "text mismatch"
            print(f"{name}: {outcome} ({status})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spider", type=Path)
    args = parser.parse_args()
    abstentions()
    if args.spider:
        probe(args.spider.resolve())
