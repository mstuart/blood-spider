"""Check that every timed response matches its observation in the full development set."""

from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mixed
import protocol as p


def crosscheck():
    import json
    report = json.loads((HERE / "mixed47.json").read_bytes(), object_pairs_hook=p.unique)
    mixed.verify(report)
    cohort, previous, _, _ = p.inputs()
    sample = set(p.sample(cohort, report["frame_bytes"], False))
    for key, version in (("baseline", 46), ("spider", 47)):
        run = p.read(HERE / f"prose{version}.json", False)
        p.check_reader(run, True)
        env = run["environment"]
        paired = report["environment"]
        p.require(env["large_file"] is True, "wrong input limit")
        p.require(env["spider"] == paired["versions"][key] and
                  env["binary_sha256"] == paired["binary_sha256"][key] and
                  env["client_sha256"] == paired["client_sha256"], "reader mismatch")
        p.require(set(run["rows"]) == sample, "wrong sample")
        for page, row in run["rows"].items():
            p.require(row["spider"] == report["rows"][page][key], "Spider output drift")
            p.require(row["trafilatura"] == previous[page]["trafilatura_md"], "peer output drift")
        print(f"Verified both Markdown readers on all {len(sample)} pages for Spider 0.{version}")


if __name__ == "__main__":
    crosscheck()
