"""Verify the two published crawl comparisons and their displayed rates offline."""

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_mixed
import compare_pool


def report(module, name):
    data = json.loads((HERE / name).read_bytes())
    module.verify(data)
    return data


def main():
    schedules = report(run_mixed, "results.json")
    reuse = report(compare_pool, "reuse.json")
    if (schedules["binaries"]["spider"] != reuse["binaries"]["spider"]
            or schedules["binaries"]["pool"] != reuse["binaries"]["after"]):
        raise ValueError("the two comparisons did not use the same candidate builds")
    for module, data, path in (
        (run_mixed, schedules, "RESULTS.md"),
        (compare_pool, reuse, "POOL.md"),
    ):
        table = module.table(data)
        if table not in (HERE / path).read_text(encoding="utf-8"):
            raise ValueError(f"update {path} from the verified report\n{table}")
    print("Verified the tables, helper and reader builds across 160 local crawls")


if __name__ == "__main__":
    main()
