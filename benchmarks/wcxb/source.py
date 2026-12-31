"""Read the pinned WCXB archives through Git. Do not execute corpus code."""

import gzip
import json
import re
import subprocess
from collections import Counter

REV = "c039d5ee9f5a3a984a0e167e63aacd04e76e78a9"


def require(test, message):
    if not test:
        raise ValueError(message)


def wcxb(repo, selected=None):
    cmd = ["git", "--no-replace-objects", "-C", str(repo)]
    paths = subprocess.check_output([*cmd, "ls-tree", "-r", "--name-only", REV]).decode().splitlines()
    pairs = {}
    for name in paths:
        match = re.fullmatch(r"(dev|test)/(ground-truth|html)/(\d+)\.(json|html\.gz)", name)
        if match:
            split, kind, key, _ = match.groups()
            pairs.setdefault((split, key), {})[kind] = name
    require(Counter(s for s, _ in pairs) == {"dev": 1497, "test": 511}, "unexpected WCXB files")
    with subprocess.Popen(
        [*cmd, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as proc:

        def blob(path):
            proc.stdin.write(f"{REV}:{path}\n".encode())
            proc.stdin.flush()
            _, kind, size = proc.stdout.readline().split()
            require(kind == b"blob", path)
            raw = proc.stdout.read(int(size))
            require(proc.stdout.read(1) == b"\n", path)
            return raw

        for (split, key), paths in sorted(pairs.items()):
            if selected is not None and (split != "test" or key not in selected):
                continue
            raw = blob(paths["ground-truth"])
            data = json.loads(raw)
            source = gzip.decompress(blob(paths["html"]))
            page_type = (data.get("_internal") or {}).get("page_type")
            if isinstance(page_type, dict):
                page_type = page_type.get("primary")
            item = data.get("ground_truth") or {}
            yield split, key, page_type, data.get("url"), item.get("main_content") or "", source, raw
        proc.stdin.close()
        require(proc.wait() == 0, "git cat-file failed")
