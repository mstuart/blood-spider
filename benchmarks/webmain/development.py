"""Compare 0.25 modes on the 176 previously scored development pages."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run
from run import counts, digest, require

FIRST = "ebf84f947aadd2ee25555448692c90c5934740fa358af7385a53dd8fe6e31443"
ARCHIVE = HERE / "development.json"
PIN = "e8ddc29fec8b417df74d70097adb93aba6fe5cb457c1e7014d3164f548dc4dd7"
MODES = {
    "article": ["article", "--text"],
    "article_large": ["article", "--text", "--large-file"],
    "markdown": ["markdown"],
    "main": ["markdown", "--main"],
    "main_large": ["markdown", "--main", "--large-file"],
}


def previous():
    raw = (HERE / "results.json").read_bytes()
    require(digest(raw) == FIRST, "first measurement changed")
    first = json.loads(raw)
    cohort = run.select()
    require(first["scores"] == run.summarize(first["rows"], cohort), "first scores changed")
    return cohort, first["rows"]


def observe(exe, path, flags, gold, md):
    try:
        proc = subprocess.run([exe, flags[0], path, *flags[1:]], capture_output=True, timeout=30, check=False)
    except subprocess.TimeoutExpired:
        return counts(gold, "", "timeout")
    if proc.returncode != 0:
        status = "empty" if proc.returncode == 1 and not proc.stdout.strip() else "error"
        return counts(gold, "", status)
    output = proc.stdout.decode("utf-8")
    return counts(gold, output, "ok", md if flags[0] == "markdown" else None)


def measure(binary, corpus, cohort, prior):
    from select_pages import checked_versions, pages

    checked_versions()
    require(run.version("markdown-it-py") == "4.0.0" and run.version("mdurl") == "0.1.2", "Markdown versions")
    md = run.engine()
    identity = digest(binary.read_bytes())
    name = subprocess.check_output([binary, "--version"], timeout=10, text=True).strip()
    changes = {mode: {} for mode in MODES}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for key, page in pages(corpus):
            if key not in cohort:
                continue
            target = page["groundtruth_content"]
            source = page["html"]
            require(cohort[key][1:] == [digest(source), digest(target)], "wrong page")
            gold = run.tokens(run.plain(target, md))
            require(len(gold) == prior[key]["words"], "wrong reference count")
            path.write_bytes(source.encode())
            for mode, flags in MODES.items():
                row = observe(binary, path, flags, gold, md)
                if row != prior[key][flags[0]]:
                    changes[mode][key] = row
    require(identity == digest(binary.read_bytes()), "binary changed")
    return {"version": name, "sha256": identity, "first": FIRST, "changes": changes}


def analyze(data, cohort, prior):
    require(data["first"] == FIRST and data["changes"].keys() == MODES.keys(), "wrong comparison")
    scores = {}
    for mode, flags in MODES.items():
        reader = flags[0]
        changed = data["changes"][mode]
        require(set(changed) <= set(cohort), "unexpected page")
        better = worse = 0
        rows = {k: dict(v) for k, v in prior.items()}
        for key, result in changed.items():
            old = prior[key][reader]
            require(result != old, "unchanged page in patch")
            n = rows[key]["words"]
            diff = run.f1(result, n, 1) - run.f1(old, n, 1)
            better += int(diff > 0)
            worse += int(diff < 0)
            rows[key][reader] = result
        scores[mode] = run.summarize(rows, cohort)[reader]
        scores[mode].update(better=better, worse=worse, changed=len(changed))
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--diagnose", type=Path)
    mode.add_argument("--create", type=Path)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify == bool(args.corpus):
        parser.error("provide --corpus only for live measurements")
    cohort, prior = previous()
    if args.verify or args.replay:
        raw = ARCHIVE.read_bytes()
        require(digest(raw) == PIN, "development archive changed")
        saved = json.loads(raw)
        require(saved["scores"] == analyze(saved, cohort, prior), "wrong summary")
        if args.verify:
            print(json.dumps(saved["scores"], indent=2))
            return
    exe = (args.create or args.diagnose or args.replay).resolve(strict=True)
    data = measure(exe, args.corpus, cohort, prior)
    if args.replay:
        require(data["changes"] == saved["changes"], "development results changed")
        print("Replayed five modes on 176 development pages")
        return
    data["scores"] = analyze(data, cohort, prior)
    print(json.dumps(data["scores"], indent=2))
    if args.create:
        with ARCHIVE.open("x") as output:
            json.dump(data, output, sort_keys=True, indent=2)
            output.write("\n")


if __name__ == "__main__":
    main()
