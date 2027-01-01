"""Compare one Spider executable with and without the title flag on the protocol 1 pages."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run
from run import canonical, digest, require

ARCHIVE = HERE / "placement52.json"
PIN = "3960887e0249f18044b001c3e0650f6c4da656e04203dd641aae0f500ac5493a"
COMMANDS = {"default": run.COMMAND, "include_title": [*run.COMMAND, "--include-title"]}
PARSER = {name: v for name, v in run.PACKAGES.items() if name != "trafilatura"}


def peers(pages):
    saved = run.verify(ARCHIVE, pages)
    require(saved["report_sha256"] == PIN, "wrong peer archive")
    return saved


def report(pages, archive, binary, replies, outputs):
    require(binary.keys() == {"version", "sha256", "exits"} and binary["exits"].keys() == COMMANDS.keys(),
            "wrong executable fields")
    require(replies.keys() == pages.keys() and all(row.keys() == COMMANDS.keys() for row in replies.values()),
            "wrong candidate membership")
    require({r["markdown_sha256"] for row in replies.values() for r in row.values()} == outputs.keys(),
            "wrong candidate evidence")

    # Adapt the two local slots only inside the original validator. Its single
    # command field cannot describe these runs, so save the real commands below.
    slots = {"default": "before", "include_title": "spider"}
    builds = {slot: dict(version=binary["version"], sha256=binary["sha256"], exit=binary["exits"][mode])
              for mode, slot in slots.items()}
    combined, evidence = {}, outputs.copy()
    for name, row in replies.items():
        combined[name] = {slot: row[mode] for mode, slot in slots.items()}
        for reader in run.PEERS:
            reply = archive["replies"][name][reader]
            combined[name][reader] = reply
            key = reply["markdown_sha256"]
            parsed = archive["outputs"][key]
            require(evidence.setdefault(key, parsed) == parsed, "conflicting Markdown evidence")
    checked = run.report(pages, builds, combined, evidence)
    scores = {n: {mode: rows[slot] for mode, slot in slots.items()} for n, rows in checked["scores"].items()}
    summary = {mode: checked["summary"][slot] for mode, slot in slots.items()}

    additions = []
    for name, page in pages.items():
        plain, titled = [outputs[replies[name][mode]["markdown_sha256"]]["markdown"] for mode in COMMANDS]
        prefix = f"# {run.STORIES[page.kind][0]}\n\n"
        if scores[name]["default"]["covered"] and titled == prefix + plain:
            additions.append(name)

    body = dict(protocol=1, runner_sha256=digest(Path(__file__).read_bytes()), commands=COMMANDS,
                parser=PARSER, binary=binary, summary=summary, exact_title_additions=additions,
                archived_peers=dict(path=ARCHIVE.name, report_sha256=PIN,
                                    summary={r: checked["summary"][r]["all"] for r in run.PEERS}),
                scores=scores, replies=replies, outputs=outputs)
    return {**body, "report_sha256": digest(canonical(body))}


def measure(pages, archive, binary):
    require({k: run.version(k) for k in PARSER} == PARSER, f"expected {PARSER}")
    parser = run.engine()
    binary = binary.resolve(strict=True)
    sha = digest(binary.read_bytes())
    label = subprocess.check_output([binary, "--version"], timeout=10).decode().strip()
    data = "".join(json.dumps(p.html) + "\n" for p in pages.values()).encode()
    replies, outputs, exits = {name: {} for name in pages}, {}, {}
    for mode, command in COMMANDS.items():
        proc = subprocess.run([binary, *command], input=data, capture_output=True, timeout=60)
        require(digest(binary.read_bytes()) == sha, "executable changed during measurement")
        exits[mode] = proc.returncode
        for name, (md, status) in zip(pages, run.decode(proc, len(pages)), strict=True):
            key = digest(md)
            replies[name][mode] = dict(status=status, markdown_sha256=key)
            if key not in outputs:
                outputs[key] = run.parse(md, parser)
    return report(pages, archive, dict(version=label, sha256=sha, exits=exits), replies, outputs)


def verify(path, pages, archive):
    saved = json.loads(path.read_bytes(), object_pairs_hook=run.unique)
    expected = report(pages, archive, saved["binary"], saved["replies"], saved["outputs"])
    require(canonical(saved) == canonical(expected), "supplement changed")
    return saved


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    for name in ("run", "verify", "replay"):
        action.add_argument("--" + name, type=Path, metavar="REPORT")
    cli.add_argument("--spider", type=Path)
    args = cli.parse_args()
    if bool(args.verify) == bool(args.spider):
        cli.error("provide --spider only for runs and replays")
    if args.run and args.run.exists():
        cli.error("choose a new output file")
    pages = run.fixtures()
    archive = peers(pages)
    if args.verify or args.replay:
        result = verify(args.verify or args.replay, pages, archive)
    if args.spider:
        fresh = measure(pages, archive, args.spider)
        if args.replay:
            require(canonical(result) == canonical(fresh), "replay differs from report")
        else:
            result = fresh
            with args.run.open("x", encoding="utf-8") as out:
                json.dump(result, out, indent=2)
                out.write("\n")
    for mode, rows in result["summary"].items():
        print(mode, rows["all"])
    print("Exact title additions", len(result["exact_title_additions"]), "of", len(pages))
    for reader, metrics in result["archived_peers"]["summary"].items():
        print("Archived", reader, metrics)


if __name__ == "__main__":
    main()
