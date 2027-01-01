"""Check the public commitments and aggregate arithmetic without the research data."""

from hashlib import sha256
import json
from math import isclose
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(ok, message):
    if not ok:
        raise ValueError(message)


def load(name, expected):
    raw = (HERE / name).read_bytes()
    check(sha256(raw).hexdigest() == expected, f"{name} digest changed")
    return json.loads(raw)


def verify():
    frozen = load("freeze.json", "e0e0ec727fcfcf1aee3513b6351fc972d84c0cfa6760d3fa24490edbc30ce72f")
    data = load("results.json", "a65532051698f97a0c30dd7e6c80a3801664a4c4dcf61cf9ea6d564a2dc06bf7")
    for name, digest in frozen["files"].items():
        check(sha256((HERE / name).read_bytes()).hexdigest() == digest, f"{name} changed")
    selection = frozen["selection"]
    n = data["pages"]
    check(n == selection["retained"] and data["sites"] == selection["sites"], "wrong cohort")
    check(n + selection["excluded"] == selection["candidates"], "wrong exclusions")
    for reader in data["readers"].values():
        counts = reader["statuses"]
        check(sum(counts.values()) == n and n - counts["ok"] == reader["zero_tokens"], "wrong statuses")
    for metric, paired in data["spider_minus_trafilatura"].items():
        check(sum(paired[k] for k in ("better", "worse", "tied")) == n, "wrong pair count")
        for scope in ("site", "page"):
            a, b = [data["readers"][k][metric][scope + "_mean"] for k in ("spider", "trafilatura")]
            check(isclose(a - b, paired[scope + "_difference"], abs_tol=1e-12), "wrong difference")
    print(f"Verified public research files and aggregate differences across {n} pages")


if __name__ == "__main__":
    verify()
