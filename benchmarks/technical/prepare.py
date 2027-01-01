"""Copy the licensed blobs from three existing full Git mirrors. Never check out a site."""

import argparse
import os
import re
import subprocess
import sys
from hashlib import sha1
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from technical import compare
from webmain.run import require

SOURCE = (r"blog/[0-9]{4}-[0-9]{2}-[0-9]{2}-[^/]+/index\.md", r"src/content/notes/[^/]+\.mdx",
          r"content/contributing/(licensing|multi-repo)\.md")
DEPLOY = (r"blog/[^/]+\.html", r"notes/[^/]+/index\.html", r"contributing/(licensing|multi-repo)/index\.html")


def git(repo, *args):
    return subprocess.check_output(
        ["git", "--no-lazy-fetch", "--no-replace-objects", "-C", str(repo), *args],
        env={"PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull},
        stdin=subprocess.DEVNULL, timeout=60,
    )


def inventory(raw, pattern):
    entries = {}
    for line in raw.split(b"\0"):
        if not line:
            continue
        meta, name = line.split(b"\t", 1)
        mode, kind, sha, size = meta.split()
        if mode != b"100644" or kind != b"blob":
            continue
        path = name.decode("utf8", "surrogateescape")
        if re.fullmatch(pattern, path):
            require(path not in entries, "ambiguous source path")
            entries[path] = [sha.decode("ascii"), int(size)]
    return entries


def copy_object(repo, output, sha, size):
    require(re.fullmatch("[0-9a-f]{40}", sha) and 0 <= size <= compare.drivers.LIMIT, "invalid identity")
    raw = git(repo, "cat-file", "blob", sha)
    require(len(raw) == size and sha1(f"blob {size}\0".encode() + raw).hexdigest() == sha, "blob changed")
    destination = output / sha
    if destination.exists():
        require(destination.read_bytes() == raw, "inconsistent blob")
    else:
        with destination.open("xb") as stream:
            stream.write(raw)


def prepare(repos, output):
    data, keys = compare.select()
    sources, trees = (compare.history.load((HERE / f"{name}.json").read_bytes())
                      for name in ("sources", "trees"))
    output.mkdir(mode=0o700)
    for i, (repo, source, tree) in enumerate(zip(repos, sources, trees, strict=True)):
        commit = git(repo, "cat-file", "commit", source["deploy"])
        require(source["source"].encode() in commit.partition(b"\n\n")[2], "deployment does not name source")
        for kind, pattern in (("source", SOURCE[i]), ("deploy", DEPLOY[i])):
            actual = inventory(git(repo, "ls-tree", "-rlz", source[kind]), pattern)
            require(actual == tree[kind], f"unexpected {kind} tree")
        for identity in tree["source"].values():
            copy_object(repo, output, *identity)
        for key in keys:
            site, _, target = data["paths"][key]
            if site == i:
                copy_object(repo, output, *tree["deploy"][target])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mirrors", nargs=3, type=Path, required=True, metavar=("PHCODE", "SURYA", "AGSTACK"))
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    prepare(arguments.mirrors, arguments.output)
    print("Verified three source and deployment pairs and copied 46 sources and 13 HTML pages")
