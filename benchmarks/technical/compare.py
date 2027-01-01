"""Freeze technical readers, score static pages offline or verify a saved report."""

import argparse
import json
import platform
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from ispras import compare as history
from technical import drivers, score
from webmain.run import digest, require

PAGES = (11, 1, 1)
SCRIPTS = ("screen.py", "sources.json", "trees.json", "reference.py", "overlap.py", "PROTOCOL.md")
FILES = (*SCRIPTS, "prepare.py", "manifest.json", "compare.py", "drivers.py", "score.py", "readability.mjs",
         "../snippets/readers/readability-js/package-lock.json", "../ispras/compare.py",
         *(f"../ispras/{name}" for name in history.INPUTS))
PIN = "451c1470da6180ab18def7c26301f3e7c45bdce8a8d9702126df71bb5ce7d0fb"


def write(path, data):
    with path.open("x", encoding="utf8") as stream:
        json.dump(data, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def hashes(paths):
    return {name: digest((HERE / name).read_bytes()) for name in paths}


def select():
    manifest = history.load((HERE / "manifest.json").read_bytes())
    require(manifest["files"] == hashes(SCRIPTS), "screen changed")
    require(manifest["prior"] == {**history.PRIOR, "ispras": 722}, "wrong prior corpus")
    kept, excluded, paths = (manifest[k] for k in ("retained", "excluded", "paths"))
    require(history.commitment(kept) == manifest["commitment"] == PIN, "article membership changed")
    require(not kept.keys() & excluded.keys() and kept.keys() | excluded.keys() == paths.keys(), "partition")
    require(all(isinstance(v, list) and v and all(isinstance(s, str) and s for s in v)
                for v in excluded.values()), "exclusion without a reason")
    sources, trees = (history.load((HERE / f"{name}.json").read_bytes()) for name in ("sources", "trees"))
    order = []
    for i, (source, tree, expected) in enumerate(zip(sources, trees, PAGES, strict=True)):
        selected = []
        for path in sorted(tree["source"]):
            key = digest(f'{source["repo"]}@{source["source"]}/{path}')
            require(paths[key][:2] == [i, path], "source identity changed")
            if key in kept:
                require(paths[key][2] in tree["deploy"], "missing deployed page")
                selected.append(key)
        require(len(selected) == expected, "wrong site count")
        order.extend(selected)
    require(len(paths) == 46 and set(order) == set(kept), "missing sources")
    return manifest, order


def spec(order):
    return dict(files=hashes(FILES), membership=PIN, order=order, readers=list(score.READERS),
                spider="0.43.0", spider_args=drivers.SPIDER_ARGS, seconds=drivers.TIMEOUT,
                bytes=drivers.LIMIT, readability="0.6.0", jsdom="31.3.0", trafilatura="2.4.0")


def runtime(commands):
    packages = dict(line.split("==") for line in (HERE / "../articles/requirements.txt").read_text().splitlines())
    packages.update({"markdown-it-py": "4.0.0", "mdurl": "0.1.2"})
    require(sys.version_info[:2] == (3, 12), "use Python 3.12")
    for name, expected in packages.items():
        require(version(name) == expected, f"wrong {name} version")
    return dict(python=platform.python_version(), packages=packages,
                node=subprocess.check_output([commands["readability"][0], "--version"], text=True).strip(),
                executables={k: digest(Path(v[0]).read_bytes()) for k, v in commands.items()})


def verify(report, plan, manifest):
    require(report.keys() == {"freeze", "rows", "summary"} and
            report["freeze"] == history.commitment(plan), "wrong frozen experiment")
    rows = report["rows"]
    require([r["id"] for r in rows] == plan["spec"]["order"], "missing or reordered result")
    for row in rows:
        item = manifest["retained"][row["id"]]
        require([row["site"], row["scores"]["reference_sha256"], row["scores"]["words"]]
                == [item[0], item[3], item[5]], "wrong site or reference")
    score.verify(rows, report["summary"])


def measure(commands, blobs, manifest, plan):
    from technical import screen

    rows = []
    for key, site, html, text in screen.inputs(blobs, manifest):
        outputs = {k: drivers.run(command, html) for k, command in commands.items()}
        rows.append(dict(id=key, site=site, scores=score.score_page(text, outputs)))
    return dict(freeze=history.commitment(plan), rows=rows, summary=score.summarize(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--select", action="store_true")
    actions.add_argument("--freeze", action="store_true")
    for verb in ("measure", "verify", "replay"):
        actions.add_argument("--" + verb, type=Path)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--blobs", type=Path)
    args = parser.parse_args()
    data, order = select()
    if args.select:
        print("Verified 46 sources, 13 pairs, three sites and 15,030 prior records in the manifest")
        return
    frozen = HERE / "freeze.json"
    if args.freeze or args.measure or args.replay:
        require(args.spider is not None, "supply --spider")
        commands = drivers.commands(args.spider)
        machine = runtime(commands)
    if args.freeze:
        write(frozen, dict(spec=spec(order), runtime=machine))
        return
    plan = history.load(frozen.read_bytes())
    require(plan["spec"] == spec(order), "protocol or sources changed")
    if args.verify or args.replay:
        saved = history.load((args.verify or args.replay).read_bytes())
        verify(saved, plan, data)
        if args.verify:
            print(json.dumps(saved["summary"], sort_keys=True, indent=2))
            return
    require(args.blobs and args.blobs.is_dir(), "supply --blobs")
    require(not args.measure or not args.measure.exists(), "choose a new report path")
    require(plan["runtime"] == machine, "reader or interpreter differs from the freeze")
    result = measure(commands, args.blobs, data, plan)
    require(runtime(commands) == machine and spec(order) == plan["spec"], "inputs changed during measurement")
    verify(result, plan, data)
    if args.measure:
        write(args.measure, result)
    else:
        require(history.commitment(result) == history.commitment(saved), "replay mismatch")
        print("Matched all 39 results, including statuses, output digests, token counts and summaries")


if __name__ == "__main__":
    main()
