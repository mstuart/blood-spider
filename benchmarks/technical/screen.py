"""Select licensed source and rendered page pairs without running readers."""

import argparse
import json
import re
import sys
from collections import Counter
from hashlib import sha1
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from technical import overlap
from technical.reference import LIMIT, project
from webmain.run import digest, require, tokens

pub = overlap.ispras.publishers
news = pub.news
RULES = (r"blog/\d{4}-\d{2}-\d{2}-[^/]+/index\.md", r"src/content/notes/[^/]+\.mdx",
         r"content/contributing/(licensing|multi-repo)\.md")
FILES = ("PROTOCOL.md", "sources.json", "trees.json", "reference.py", "screen.py", "overlap.py")


def metadata(name):
    return json.loads((HERE / name).read_bytes(), object_pairs_hook=pub.unique)


def blob(folder, identity):
    sha, size = identity
    require(re.fullmatch("[a-f0-9]{40}", sha) and 0 <= size <= LIMIT, "invalid blob identity")
    path = folder / sha
    require(path.stat().st_size == size, "wrong file size")
    data = path.read_bytes()
    require(len(data) == size and sha1(f"blob {size}\0".encode() + data).hexdigest() == sha,
            "wrong Git object")
    return data


def pair(index, path, slug):
    require(re.fullmatch(RULES[index], path), "source outside protocol")
    if index == 0:
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", slug):
            return f"blog/{slug}.html"
        return None
    stem = Path(path).stem
    return ("notes" if index == 1 else "contributing") + f"/{stem}/index.html"


def candidates(folder):
    """Keys identify sources. Validate their contents before following a slug."""
    items = []
    for i, (site, trees) in enumerate(zip(metadata("sources.json"), metadata("trees.json"), strict=True)):
        for path, identity in sorted(trees["source"].items()):
            key = digest(f'{site["repo"]}@{site["source"]}/{path}')
            if identity[1] > LIMIT:
                slug, text, reason = "", "", "oversized source"
            else:
                slug, text, reason = project(blob(folder, identity))
            target = pair(i, path, slug)
            html = trees["deploy"].get(target)
            if not html:
                reason = reason or "missing or ambiguous pairing"
            elif html[1] > LIMIT:
                reason = reason or "oversized deployment"
            items.append((key, i, path, target, html, text, reason))
    # A second source can claim a slug even when its body is dynamic.
    counts = Counter((i, target) for _, i, _, target, *_ in items if target)
    sources = metadata("sources.json")
    for key, i, path, target, html, text, reason in items:
        if counts[i, target] > 1:
            reason = reason or "duplicate pairing"
        raw = b"" if reason else blob(folder, html)
        url = "https://" + sources[i]["domain"] + "/" + (target or "").removesuffix("index.html").removesuffix(".html")
        yield key, [i, path, target], url, raw, text, reason


def audit(args):
    require(sys.version_info[:2] == (3, 12) and version("markdown-it-py") == "4.0.0", "check interpreter")
    pub.old.checked_versions()
    matches = news.Overlap()
    paths, rows, bodies = {}, {}, {}
    for key, paths_for_key, url, raw, text, reason in candidates(args.blobs):
        require(key not in paths, "duplicate source")
        paths[key] = paths_for_key
        if reason:
            matches.excluded[key].add(reason)
            continue
        rows[key], body = pub.inspect(matches, key, url, raw, text)
        bodies[key] = (tokens(text), body)
    pub.internal_matches(matches, bodies)
    prior = overlap.prior(matches, args)
    matches.propagate()
    excluded = {key: sorted(reasons) for key, reasons in matches.excluded.items() if reasons}
    kept = {key: row for key, row in rows.items() if key not in excluded}
    require(len(kept) + len(excluded) == len(paths) == 46 and all(kept.values()), "incomplete audit")
    return dict(files={name: digest((HERE / name).read_bytes()) for name in FILES}, prior=prior,
                paths=paths, excluded=excluded, retained=kept, commitment=news.commitment(kept),
                columns=["site_sha256", "raw_sha256", "input_sha256", "text_sha256", "words_sha256", "tokens"])


def inputs(folder, manifest):
    remaining = set(manifest["retained"])
    for key, paths, _, raw, text, reason in candidates(folder):
        if key in remaining:
            row = manifest["retained"][key]
            require(not reason and paths == manifest["paths"][key], "wrong pairing")
            require(pub.commitment(row[0], raw, text, tokens(text)) == row, "wrong technical article")
            remaining.remove(key)
            yield key, row[0], raw, text
    require(not remaining, "missing articles")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("blobs", "ispras", "publishers", "full", "webmain", "archive", "articles", "snippets",
                   "readability", "dragnet", "wcxb", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    require(not args.output.exists(), "choose a new output")
    result = audit(args)
    kept = result["retained"]
    print(len(kept), "pages on", len({row[0] for row in kept.values()}), "sites", result["commitment"])
    print(Counter(reason for reasons in result["excluded"].values() for reason in reasons))
    with args.output.open("x") as output:
        json.dump(result, output, sort_keys=True, indent=2)
        output.write("\n")
