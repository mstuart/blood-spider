"""Check paired article blocks offline or compare two local builds with Trafilatura."""

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from fixtures import STORIES, fixtures as generate
from prose_tables.run import COMMAND, PACKAGES, PEERS, canonical, decode, unique
from webmain.run import digest, engine, require, tokens

READERS = ("before", "spider", *PEERS)
SOURCES = ("block_placement/fixtures.py", "block_placement/run.py", "numbered_code/run.py",
           "prose_tables/run.py", "webmain/run.py")


def fixtures():
    pages = generate()
    data = [[n, p.html, p.words, p.target, p.links] for n, p in pages.items()]
    require(digest(canonical(data)) == "88d43b613e379dd4d89995ebc892b8270019c0352ef5fb9850e844b22febbeaf",
            "protocol 1 fixtures changed")
    return pages


def parse(md, parser):
    from lxml import html

    tree = html.fragment_fromstring(parser.render(md), create_parent=True,
                                    parser=html.HTMLParser(no_network=True))
    for node in tree.xpath(".//script|.//style|.//template|.//noscript"):
        node.drop_tree()
    return dict(markdown=md, text=" ".join(tree.itertext()),
                links=[[" ".join(a.text_content().split()), a.get("href")] for a in tree.xpath(".//a[@href]")])


def score(case, output):
    words, links = tokens(output["text"]), output["links"]
    want, got, target = Counter(case.words), Counter(words), Counter(case.target)
    hit = sum((want & got).values())
    matching = sum(pair in links for pair in case.links) if words else 0
    row = dict(covered=bool(words), word_f1=2 * hit / (len(case.words) + len(words)),
               ordered_article=words == case.words)
    if case.placement == "body":
        retained = target <= got
        start = words.index(case.target[0]) if retained else 0
        exact = (retained and sum(got[w] for w in target) == len(case.target)
                 and words[start:start + len(case.target)] == case.target)
        row.update(retained=retained, exact_block=exact, links=matching)
    else:
        urls = {url for _, url in case.links}
        leaked = bool(target.keys() & got.keys()) or any(url in urls for _, url in links)
        row.update(false_inclusion=leaked, false_links=matching, clean=not leaked and row["ordered_article"])
    return row


def summarize(pages, scores, reader, kind=None):
    rows = [scores[k][reader] for k, p in pages.items() if not kind or p.kind == kind]
    counts = {key: sum(row.get(key, 0) for row in rows) for key in
              ("covered", "ordered_article", "retained", "exact_block", "links",
               "false_inclusion", "false_links", "clean")}
    return dict(pages=len(rows), body_links=sum(len(p.links) for p in pages.values()
                if p.placement == "body" and (not kind or p.kind == kind)),
                mean_word_f1=mean(row["word_f1"] for row in rows), **counts)


def report(pages, builds, replies, outputs):
    require(builds.keys() == {"before", "spider"} and replies.keys() == pages.keys(), "wrong inputs")
    for key, output in outputs.items():
        require(output.keys() == {"markdown", "text", "links"}, "wrong output fields")
        md, text, links = output["markdown"], output["text"], output["links"]
        require(isinstance(md, str) and digest(md) == key and isinstance(text, str), "bad output identity")
        require(isinstance(links, list) and all(isinstance(pair, list) and len(pair) == 2
                and all(isinstance(v, str) for v in pair) for pair in links), "bad links")
        require(md.strip() or not (text.strip() or links), "content on blank reply")
    used, scores, failed = set(), {}, set()
    for name, case in pages.items():
        require(replies[name].keys() == set(READERS), "wrong readers")
        scores[name] = {}
        for reader, reply in replies[name].items():
            require(reply.keys() == {"status", "markdown_sha256"}, "wrong reply fields")
            status, key = reply["status"], reply["markdown_sha256"]
            require(status in ("ok", "empty") or (reader in builds and status == "error"), "bad status")
            require(key in outputs and (status == "ok") == bool(outputs[key]["markdown"]), "bad reply")
            if status != "ok":
                failed.add(reader)
            used.add(key)
            scores[name][reader] = score(case, outputs[key])
    require(used == outputs.keys(), "unused output")
    for reader, build in builds.items():
        require(build.keys() == {"version", "sha256", "exit"}, "wrong build")
        require(re.fullmatch(r"spider \d+\.\d+\.\d+[-+.\w]*", build["version"]), "wrong version")
        require(re.fullmatch("[0-9a-f]{64}", build["sha256"]), "wrong binary hash")
        require(type(build["exit"]) is int and build["exit"] == int(reader in failed), "wrong exit")
    expected = {name: dict(html_sha256=digest(p.html), gold_sha256=digest(canonical([p.words, p.target, p.links])),
                           words=len(p.words), block_words=len(p.target), links=len(p.links))
                for name, p in pages.items()}
    summary = {reader: {kind or "all": summarize(pages, scores, reader, kind) for kind in (None, *STORIES)}
               for reader in READERS}
    body = dict(protocol=1, source_sha256={p: digest((HERE.parent / p).read_bytes()) for p in SOURCES},
                command=COMMAND, options=PEERS, packages=PACKAGES, builds=builds, summary=summary,
                expected=expected, scores=scores, replies=replies, outputs=outputs)
    return {**body, "report_sha256": digest(canonical(body))}


def measure(pages, binaries):
    require({name: version(name) for name in PACKAGES} == PACKAGES, f"expected {PACKAGES}")
    from trafilatura import extract

    parser = engine()
    builds, replies, outputs = {}, {name: {} for name in pages}, {}

    def record(name, reader, md, status):
        key = digest(md)
        replies[name][reader] = dict(status=status, markdown_sha256=key)
        if key not in outputs:
            outputs[key] = parse(md, parser)

    data = "".join(json.dumps(p.html) + "\n" for p in pages.values()).encode()
    for reader, binary in binaries.items():
        binary = binary.resolve(strict=True)
        sha = digest(binary.read_bytes())
        label = subprocess.check_output([binary, "--version"], timeout=10).decode().strip()
        proc = subprocess.run([binary, *COMMAND], input=data, capture_output=True, timeout=60)
        require(digest(binary.read_bytes()) == sha, "reader changed during measurement")
        builds[reader] = dict(version=label, sha256=sha, exit=proc.returncode)
        for name, (md, status) in zip(pages, decode(proc, len(pages)), strict=True):
            record(name, reader, md, status)
    for reader, options in PEERS.items():
        for name, case in pages.items():
            md = extract(case.html, **options) or ""
            record(name, reader, md, "ok" if md else "empty")
    return report(pages, builds, replies, outputs)


def verify(path, pages):
    saved = json.loads(path.read_bytes(), object_pairs_hook=unique)
    expected = report(pages, saved["builds"], saved["replies"], saved["outputs"])
    require(canonical(expected) == canonical(saved), "report changed")
    return saved


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    for name in ("run", "verify", "replay"):
        action.add_argument("--" + name, type=Path, metavar="REPORT")
    cli.add_argument("--before", type=Path)
    cli.add_argument("--spider", type=Path)
    args = cli.parse_args()
    pages = fixtures()
    if args.verify:
        result = verify(args.verify, pages)
    else:
        if not args.before or not args.spider:
            cli.error("--before and --spider required for runs and replays")
        if args.run and args.run.exists():
            cli.error("choose a new output file")
        if args.replay:
            saved = verify(args.replay, pages)
        result = measure(pages, {"before": args.before, "spider": args.spider})
        if args.replay:
            require(canonical(result) == canonical(saved), "replay differs from report")
        else:
            with args.run.open("x", encoding="utf-8") as out:
                json.dump(result, out, indent=2)
                out.write("\n")
    for reader, rows in result["summary"].items():
        print(reader, rows["all"])


if __name__ == "__main__":
    main()
