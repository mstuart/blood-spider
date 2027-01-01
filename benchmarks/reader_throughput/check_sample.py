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


def check_all():
    import json
    pair = json.loads((HERE / "mixed48.json").read_bytes(), object_pairs_hook=p.unique)
    mixed.verify(pair, mixed.NEXT)
    old = json.loads((HERE / "mixed47.json").read_bytes(), object_pairs_hook=p.unique)
    mixed.verify(old)
    run = p.read(HERE / "all48.json", False)
    p.check_reader(run, True, True)
    env = run["environment"]
    linked = pair["environment"]
    p.require(env["large_file"] is True and env["spider"] == linked["versions"]["spider"],
              "wrong full reader mode")
    p.require(env["binary_sha256"] == linked["binary_sha256"]["spider"] and
              env["client_sha256"] == linked["client_sha256"] and
              linked["binary_sha256"]["baseline"] == old["environment"]["binary_sha256"]["spider"],
              "full reader mismatch")
    _, previous, _, _ = p.inputs()
    p.require(run["rows"].keys() == pair["rows"].keys(), "incomplete comparison")
    for key, row in run["rows"].items():
        p.require(pair["rows"][key]["baseline"] == old["rows"][key]["spider"], "baseline drift")
        p.require(row["spider"] == pair["rows"][key]["spider"], "current output drift")
        p.require(row["trafilatura"] == previous[key]["trafilatura_md"], "archived peer drift")
    print("Verified both readers on all 388 pages and matched the previous Spider baseline")


def check_successor(previous, version):
    import json
    report = json.loads((HERE / f"mixed{version}.json").read_bytes(), object_pairs_hook=p.unique)
    mixed.verify(report, mixed.PAIRS[f"{previous}-{version}"])
    base = p.read(HERE / f"all{previous}.json", False)
    p.require(report["environment"]["binary_sha256"]["baseline"] == base["environment"]["binary_sha256"],
              "wrong comparison baseline")
    p.require(base["rows"].keys() == report["rows"].keys(), "wrong comparison panel")
    run = p.read(HERE / f"all{version}.json", False)
    p.check_reader(run, True, True)
    env = run["environment"]
    p.require(env["large_file"] is True and
              env["spider"] == report["environment"]["versions"]["spider"] and
              env["binary_sha256"] == report["environment"]["binary_sha256"]["spider"] and
              env["client_sha256"] == report["environment"]["client_sha256"], "wrong comparison build")
    p.require(run["rows"].keys() == base["rows"].keys(), "wrong timed panel")
    for key, row in report["rows"].items():
        p.require(row["spider"] == run["rows"][key]["spider"], "timed result drift")
        p.require(run["rows"][key]["trafilatura"] == base["rows"][key]["trafilatura"], "peer drift")
        p.require(row["baseline"] == base["rows"][key]["spider"], "comparison baseline drift")
    print(f"Verified both timed readers on all 388 pages for Spider 0.{version} and its 0.{previous} baseline")


if __name__ == "__main__":
    crosscheck()
    check_all()
    for previous, version in ((48, 49), (49, 50), (50, 52), (52, 53), (53, 54), (54, 56)):
        check_successor(previous, version)
