"""Recompute the reported exact matches and times for the 0.20 saved-page comparison."""

from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
field = runpy.run_path(str(HERE.parent / "field" / "verify.py"))
checked = runpy.run_path(str(HERE.parent / "checked" / "run.py"))
load, check = field["load"], field["check"]


def verify():
    titles = load(HERE / "titles.json")
    current = load(HERE / "prices.json")
    previous = load(HERE / "prices-0.19.json")
    field["field"](titles)
    check(len(titles["samples"]["spider"]) == 3, "expected three samples per engine")
    check(all(item["exact"] == 10000 for item in titles["summary"].values()), "unexpected title mismatch")
    for version, report in [("spider 0.20.0", current), ("spider 0.19.0", previous)]:
        checked["verify"](report)
        check(report["spider"] == version, "price build changed")
    check(current["spider"] == titles["version"] and current["spider_sha256"] == titles["binary"],
          "title and price runs use different candidate binaries")
    check(previous["outputs"] == current["outputs"], "price values or statuses changed")
    check(current["fixtures_sha256"] == previous["fixtures_sha256"], "different price fixtures")
    print("Verified 30 title trials and two sets of seven price rounds")


if __name__ == "__main__":
    verify()
