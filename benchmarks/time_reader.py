"""Time another reader build only after its output matches the scored 0.6 reference."""
import argparse
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "benchmarks"))
from reader_snapshots import verify_replay

sys.path.insert(0, str(root / "benchmarks/articles"))
import throughput as runner


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", nargs="?", type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    folder = root / "benchmarks/quality"
    paired = json.loads((folder / "results.json").read_text())
    fresh = json.loads((folder.parent / "readability/results.json").read_text())
    data = paired["articles"]
    if args.verify:
        if any((args.corpus, args.spider, args.output, args.replay)):
            parser.error("--verify checks the saved 0.9 artifacts only")
        args.replay = folder / "replay-0.9.0.json"
        measurements = json.loads((folder / "throughput-0.9.0.json").read_text())
        info = measurements["spider"]
        if info["version"] != "spider 0.9.0":
            raise ValueError("unexpected Spider version")
    else:
        if not all((args.corpus, args.spider, args.output, args.replay)):
            parser.error("supply the corpus, --spider, --replay and --output")
        info = runner.binary_info(args.spider.resolve(strict=True))
    replay = json.loads(args.replay.read_text())
    if args.verify:
        for label, sample in (("articles", data["live"]["article"]),
                              ("snippets", paired["snippets"]["live"]["article"]),
                              ("readability", fresh["readers"]["spider"])):
            issues = (len(sample["failures"]) if "failures" in sample else
                      sum(status != "ok" for status in sample["status"]))
            if replay[label] != dict(pages=len(sample["rows"]), non_ok=issues, output_sha256=sample["output_sha256"]):
                raise ValueError(f"{label} output changed")
    else:
        verify_replay(replay, info)
    reference = data["live"][runner.ARTICLE]
    if info != replay["executable"] or replay["articles"]["output_sha256"] != reference["output_sha256"]:
        raise ValueError("First replay this build with benchmarks/replay_reader.py")
    # Retain the scored output hash, reader failures and input ordering.
    reference.update(info)
    if args.verify:
        runner.verify(measurements, data)
        print("Verified the 0.9 replay and all seven timing passes")
        return
    measurements = runner.measure(args, data)
    runner.verify(measurements, data)
    with args.output.open("x") as dest:
        json.dump(measurements, dest, indent=2)
        dest.write("\n")
    print(json.dumps(measurements["results"], indent=2))


if __name__ == "__main__":
    main()
