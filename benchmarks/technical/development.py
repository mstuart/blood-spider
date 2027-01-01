"""Replay Spider prose offline on the technical development set, keeping both frozen peers."""

import argparse
import platform
import re
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from technical import compare, drivers, score
from webmain.run import counts, digest, require, tokens

FIRST = "c13e80263063964ca54ac1048b6af4fd7fc027ce860effb89240ccd75aefa73e"
FREEZE = "ce46d3caa54e83b280974d97387d3813521cba0e84114473981ebdd17b6ccfc5"


def reference():
    manifest, order = compare.select()
    frozen = (HERE / "freeze.json").read_bytes()
    raw = (HERE / "results.json").read_bytes()
    require(digest(frozen) == FREEZE and digest(raw) == FIRST, "original pilot changed")
    plan, first = map(compare.history.load, (frozen, raw))
    require(plan["spec"] == compare.spec(order), "protocol or sources changed")
    compare.verify(first, plan, manifest)
    return plan, manifest, first


def report(label, binary, rows, first):
    require(re.fullmatch(r"spider [0-9]+\.[0-9]+\.[0-9]+", label), "wrong Spider version")
    require(score.sha(binary), "invalid executable hash")
    body = dict(development=label, binary_sha256=binary, first_sha256=FIRST,
                script_sha256=digest(Path(__file__).read_bytes()), rows=rows, summary=score.summarize(rows))
    for page, old in zip(rows, first["rows"], strict=True):
        # Replacing just this field must recover the complete frozen page.
        restored = {**page, "scores": {**page["scores"], "spider": old["scores"]["spider"]}}
        require(restored == old, "changed page, reference or peer")
        current, original = page["scores"]["spider"], old["scores"]["spider"]
        if current[-1] == original[-1]:
            require(current[:3] == original[:3], "same Spider output with different counts")
    return {**body, "sha256": compare.history.commitment(body)}


def verify(saved, first):
    expected = report(saved["development"], saved["binary_sha256"], saved["rows"], first)
    require(compare.history.commitment(saved) == compare.history.commitment(expected),
            "development report drift")
    return expected


def observe(spider, inputs, first):
    command = [str(spider), *drivers.SPIDER_ARGS]
    rows = []
    for (key, site, html, text), old in zip(inputs, first["rows"], strict=True):
        require((key, site) == (old["id"], old["site"]), "wrong page or order")
        require(digest(text) == old["scores"]["reference_sha256"], "different reference")
        status, output = drivers.run(command, html)
        current = counts(tokens(text), output, status)
        rows.append(dict(id=key, site=site, scores={**old["scores"], "spider": current}))
    return rows


def measure(spider, blobs, plan, manifest, first):
    from technical import screen

    runtime = plan["runtime"]
    require(platform.python_version() == runtime["python"], "wrong Python version")
    for package in ("markdown-it-py", "mdurl"):
        require(version(package) == runtime["packages"][package], f"wrong {package} version")
    binary = digest(spider.read_bytes())
    label = subprocess.check_output([spider, "--version"], text=True, timeout=drivers.TIMEOUT).strip()
    rows = observe(spider, screen.inputs(blobs, manifest), first)
    require(digest(spider.read_bytes()) == binary, "executable changed during measurement")
    require(reference() == (plan, manifest, first), "pilot changed during measurement")
    return report(label, binary, rows, first)


def display(result, first):
    print("Development:", result["development"], result["binary_sha256"])
    changed = sum(page != old for page, old in zip(result["rows"], first["rows"], strict=True))
    print(f"Word / four-word F1. Spider change from 0.43.0 ({changed} changed rows). Peers frozen.")
    summary, original = result["summary"], first["summary"]
    groups = [(site[:10], item, original["sites"][site]) for site, item in summary["sites"].items()]
    for name in ("pages", "site_mean"):
        groups.append((name, summary[name], original[name]))
    for name, group, old in groups:
        fields = []
        for reader in score.READERS:
            values = group["readers"][reader]
            fields.append(f"{reader} {values['f1']:.6f}/{values['four']:.6f}")
        change = [group["readers"]["spider"][m] - old["readers"]["spider"][m] for m in score.METRICS]
        print(f"{name} ({group['count']})", *fields, f"change {change[0]:+.6f}/{change[1]:+.6f}")
    for reader, item in summary["pages"]["readers"].items():
        print(reader, f"coverage {item['coverage']:.1%}", *(f"{s}={n}" for s, n in item["statuses"].items() if n))
    for pair, metrics in summary["pages"]["paired"].items():
        print(pair, "page wins/losses/ties", *(f"{m} {v['wins']}/{v['losses']}/{v['ties']}"
                                              for m, v in metrics.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ("measure", "verify", "replay"):
        mode.add_argument("--" + name, type=Path, metavar="REPORT")
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--blobs", type=Path)
    args = parser.parse_args()
    if args.verify and (args.spider or args.blobs):
        parser.error("verification does not use binaries or blobs")
    if not args.verify and not (args.spider and args.blobs):
        parser.error("measurement and replay require --spider and --blobs")
    plan, manifest, first = reference()
    if args.verify or args.replay:
        saved = compare.history.load((args.verify or args.replay).read_bytes())
        saved = verify(saved, first)
        if args.verify:
            display(saved, first)
            return
    require(not args.measure or not args.measure.exists(), "choose a new report path")
    result = measure(args.spider.resolve(strict=True), args.blobs, plan, manifest, first)
    if args.measure:
        compare.write(args.measure, result)
    else:
        require(result["sha256"] == saved["sha256"], "development replay mismatch")
        print("Matched all", len(result["rows"]), "Spider observations and both frozen peers")
    display(result, first)


if __name__ == "__main__":
    main()
