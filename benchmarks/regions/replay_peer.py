"""Replay only Trafilatura on every pinned mixed page, offline."""

import argparse
import multiprocessing
import platform
import sys
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from development import baseline, ex, require


@cache
def reader():
    from trafilatura import extract

    return extract, ex.engine()


def observe(source, words):
    extract, md = reader()
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        path.write_bytes(source.encode())
        return ex.observe("trafilatura", {}, extract, path, words, md)


def compare(expected, actual):
    if actual != expected:
        fields = ("tokens", "word matches", "four-token matches", "status", "output digest")
        changed = [name for name, a, b in zip(fields, expected, actual, strict=True) if a != b]
        raise ValueError(f"Trafilatura changed {', '.join(changed)} ({expected[3]} to {actual[3]})")


def check(expected, future):
    compare(expected, future.result())


def replay(pages, prior, serial=False):
    # Extraction still runs in a separate process with the same timeout.
    # Omit the outer pool on hosts with a small process allowance.
    if serial:
        for expected, (key, source, words) in zip(prior, pages, strict=True):
            require(key == expected, "page order changed")
            compare(prior[key]["trafilatura"], observe(source, words))
        return
    # Bound the number of private pages in memory. Require a result from every
    # submission, including if a worker exits cleanly without returning one.
    pending = deque()
    with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context("fork")) as pool:
        for expected, (key, source, words) in zip(prior, pages, strict=True):
            require(key == expected, "page order changed")
            pending.append((prior[key]["trafilatura"], pool.submit(observe, source, words)))
            if len(pending) == 8:
                check(*pending.popleft())
        for pair in pending:
            check(*pair)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", type=Path, required=True)
    parser.add_argument("--serial", action="store_true", help="process one page at a time without a worker pool")
    args = parser.parse_args()
    data, prior = baseline()
    plan = ex.protocol(data)
    require(
        f"{sys.platform}-{platform.machine()}" == plan["target"]
        and platform.python_implementation() == "CPython"
        and platform.python_version() == plan["python"],
        "wrong platform or Python",
    )
    for name, pin in plan["packages"].items():
        require(version(name) == pin, f"expected {name}=={pin}")
    replay(ex.inputs(args.full, data), prior, args.serial)
    print("Reproduced Trafilatura counts, statuses and output digests for", len(prior), "pages")


if __name__ == "__main__":
    main()
