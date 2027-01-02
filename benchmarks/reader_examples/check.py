"""Verify saved measurements and optionally compare run.py output with the combined build."""

import argparse
import json
import sys
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from webmain.run import digest, f1, require

CANDIDATE = "76f6be70c9706e969c4a6f110fe13466feca1837fdd3ac2ab22a2f55a78b235c"
BUILDS = {"base": "7c93d5d1265981f6bae3432dda66d6689438f5e1a714ede3c1a781cfb41e66e9",
          "trial": "b88acec9c4a058a658646dc522cff09445452e91d50f95d2f2516309664723c8",
          "combined": CANDIDATE}
ARCHIVES = {
    "base": "4965c13eb5671ffbacbfe0a30e6ff5557285d32d48c460832279972f2ecd644e",
    "trial": "dcbef258c21b2d4331935068ba5b05967eaade12b7de4c06972286dd2b1a114b",
    "combined": "6fe3dbaf253f8cdc4d51e753428c6e0a8b8b766c5317fc4a11fd0a06a66577b6",
}
MODES = {"article": {"article", "retry", "trafilatura"}, "mixed": {"focus", "trafilatura"}}


def archive(name):
    raw = (HERE / (name + ".json")).read_bytes()
    require(digest(raw) == ARCHIVES[name], f"changed archive: {name}")
    return json.loads(raw)


def verify(sample):
    rows = sample["rows"]
    require(len(rows) == 6, "wrong number of examples")
    for gold, predicted, words, four, status in rows.values():
        require(all(type(v) is int and v >= 0 for v in (gold, predicted, words, four)) and gold >= 4,
                "invalid counts")
        require(words <= min(gold, predicted) and four <= min(words, gold - 3, max(0, predicted - 3)),
                "more hits than tokens")
        require(status in {"ok", "abstain", "error"} and (status == "ok" or predicted == 0), "invalid status")
    for key, length in (("word", 1), ("four", 4)):
        expected = mean(f1(row[1:], row[0], length) for row in rows.values())
        require(sample[key] == expected, "invalid F1")
    require(sample["errors"] == sum(r[-1] == "error" for r in rows.values()), "wrong error count")
    require(sample["empty"] == sum(r[1] == 0 and r[-1] != "error" for r in rows.values()), "wrong empty count")
    require(len(sample["passes"]) == 6, "expected six rounds")
    ns, kib = zip(*sample["passes"], strict=True)
    require(all(type(v) is int and v > 0 for v in ns + kib), "invalid time or PSS")
    require(sample["pages_s"] == len(rows)*16*1e9/median(ns) and sample["pss_kib"] == median(kib),
            "invalid rate or PSS")


def check():
    fixed, labels, peer = {}, {}, {}
    for name, sha in BUILDS.items():
        data = archive(name)
        build = data["build"]
        require(build["spider"] == sha and build["runner"] == digest((HERE / "run.py").read_bytes())
                and build["copies"] == 16 and build["packages"]["trafilatura"] == "2.4.0", "wrong build")
        for k in ("cpu", "python", "packages"):
            require(fixed.setdefault(k, build[k]) == build[k], "environment drift")
        seen = set()
        for sample in data["samples"]:
            verify(sample)
            key, mode = sample["group"], sample["reader"]
            require((key, mode) not in seen and mode in MODES[key], "unexpected sample")
            seen.add((key, mode))
            refs = [sample["inputs"], {k: r[0] for k, r in sample["rows"].items()}]
            require(labels.setdefault(key, refs) == refs, "different inputs")
            if mode == "trafilatura":
                require(peer.setdefault(key, sample["rows"]) == sample["rows"], "different peer counts")
            print(name, key, mode, *(round(sample[k], 5) for k in ("word", "four", "pages_s", "pss_kib")),
                  "empty", sample["empty"], "errors", sample["errors"])
        require(len(seen) == sum(map(len, MODES.values())), "missing sample")


def check_live(lines):
    reference = archive("combined")
    expected = {(s["group"], s["reader"]): s for s in reference["samples"]}
    lines = iter(lines)
    tag, _, raw = next(lines, "").partition(" ")
    require(tag == "READER_BUILD", "missing build")
    build = json.loads(raw)
    require(all(build[k] == reference["build"][k] for k in ("runner", "copies")), "wrong runner")
    require(build["packages"]["trafilatura"] == "2.4.0", "wrong peer")
    for line in lines:
        tag, _, raw = line.partition(" ")
        require(tag == "READER_SAMPLE", "unexpected log entry")
        sample = json.loads(raw)
        verify(sample)
        key = sample["group"], sample["reader"]
        require(key in expected, f"unexpected or duplicate sample: {key}")
        saved = expected.pop(key)
        require(sample["inputs"] == saved["inputs"], f"changed inputs: {key}")
        require(sample["rows"] == saved["rows"], f"changed rows: {key}")
    require(not expected, f"missing samples: {list(expected)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", type=Path, metavar="LOG", help="stdout from run.py")
    args = parser.parse_args()
    check()
    if args.live:
        check_live(args.live.read_text(encoding="utf-8").splitlines())
        print("Live inputs and reader counts match combined.json")
