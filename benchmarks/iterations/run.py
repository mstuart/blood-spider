"""Replay the regression cases added in five successive rounds of development."""

import argparse
import json
import subprocess
import sys
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGES = ("scrapling", "lxml", "scrapy", "trafilatura", "markdownify", "cmarkgfm", "feedparser")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spider", type=Path, required=True)
    parser.add_argument(
        "--require-complete", action="store_true", help="Fail on a missing mode or incorrect answer."
    )
    args = parser.parse_args()
    binary = args.spider.resolve(strict=True)
    digest = sha256(binary.read_bytes()).hexdigest()
    result = {
        "binary_sha256": digest,
        "version": subprocess.check_output([binary, "--version"], timeout=10, text=True).strip(),
        "packages": {k: version(k) for k in PACKAGES},
        "tests": {},
    }
    failures = []
    cases = [f"{area}{i}" for i in range(1, 6) for area in ("reader", "markup", "crawl")]
    for case in [*cases, "frames", "links", "mixed", "selection", "many"]:
        driver = HERE / ("selection.py" if case == "many" else case + ".py")
        command = [sys.executable, "-I", "-B", driver, binary]
        if case == "many":
            command.append("--many")
        measured = json.loads(subprocess.check_output(command, timeout=90))
        result["tests"][case] = measured
        for control in measured.get("controls", []):
            if control["spider"] != control["lxml"]:
                failures.append(f"{case} selector disagrees with lxml")
        if case == "frames":
            continue
        engines = ["spider", "spider_xpath"] if case in ("selection", "many") else ["spider"]
        for engine in engines:
            actual = measured["scores"][engine]
            total = measured["total"]
            if total <= 0 or actual != total:
                failures.append(f"{case} {engine} matched {actual}/{total}")
    if sha256(binary.read_bytes()).hexdigest() != digest:
        raise ValueError("binary changed during measurement")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if failures and args.require_complete:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    main()
