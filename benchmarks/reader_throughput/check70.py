"""Check the identities and shared outputs across the 0.70 replay files."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / (name + ".json")).read_bytes())


def verify(current):
    previous = read("regions/focus69")
    baseline = previous["binary_sha256"]
    article = read("wcxb/guides65/article70")
    sites = read("wcxb/mixed_sites/focus70")
    assert article["identity"]["spider"] == dict(version="spider 0.70.0", sha256=current)
    assert article["identity"]["previous"] == dict(version="spider 0.69.0", sha256=baseline)
    assert sites["identity"]["binary_sha256"] == dict(before=baseline, after=current)

    repeat = read("wcxb/mixed_sites/focus70-repeat")
    assert repeat["identity"] == sites["identity"]
    for cohort in ("mixed_sites", "transfer"):
        assert repeat["groups"][cohort]["changes"] == sites["groups"][cohort]["changes"]

    old = read("wcxb/readers64/results69")
    new = read("wcxb/readers64/results70")
    assert new["spider"] == article["identity"]["spider"] and new["ids"] == old["ids"]
    for key, source in [("default", "article"), ("trafilatura", "trafilatura")]:
        patch = article["changes"][key]
        live = [patch.get(k, row) for k, row in zip(old["ids"], old["rows"][source], strict=True)]
        assert live == new["rows"][source], f"article output drift: {key}"

    replay = read("regions/focus70-replay")
    source = hashlib.sha256((ROOT / "regions/focus69.json").read_bytes()).hexdigest()
    del previous["changes"]
    assert replay == dict(previous, version="spider 0.70.0", binary_sha256=current, reference_sha256=source)
    timing = read("regions/efficiency70")
    assert timing["binary_sha256"] == current and not timing["spider_changes"]

    old = read("reader_throughput/all69")
    new = read("reader_throughput/all70")
    assert new["environment"]["binary_sha256"] == current
    assert new["frame_bytes"] == old["frame_bytes"]
    assert new["rows"] == old["rows"], "prose or peer status, digest or token counts changed"
    variants = dict(
        markers="cb5b82027343f7f52c9581849056a371c91e928008c3bcf54e7e123bf0303c93",
        prune="8eaad698cc18a7f11b60b5b624a35d3af39f8a6b9a8533617ece616722f2e7e9",
        transfer="f04a78eb8c0153ef397fdf611c1733b5b062b3ceed861fc0d0b9b9383bb1411c",
        combined=current,
    )
    for name, after in variants.items():
        env = read("reader_throughput/frame-" + name)["environment"]
        assert env["binary_sha256"] == dict(before=baseline, after=after)
        assert env["versions"]["after"] == ("spider 0.70.0" if name == "combined" else "spider 0.69.0")


if __name__ == "__main__":
    verify(sys.argv[1])
    print("Matched 0.70 reader identities and shared outputs across the replay files")
