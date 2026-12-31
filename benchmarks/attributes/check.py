"""Recheck an unpacked binary against pinned lxml values and path round trips."""

import json
import sys
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import FRAGMENTS, digest, fixtures, measure

PIN = "20bca0057f893f4850edb7c3e402776721e21dc20efd148e2cb35ef181863986"


def check(binary):
    data = Path(__file__).with_name("comparison.json").read_bytes()
    if sha256(data).hexdigest() != PIN:
        raise ValueError("attribute comparison changed")
    saved = json.loads(data)
    pages, reference = fixtures()
    if (
        digest([pages, FRAGMENTS]) != saved["fixture_sha256"]
        or digest(reference) != saved["reference_sha256"]
    ):
        raise ValueError("inputs or lxml reference changed")
    now = measure(binary, pages, reference)
    for name, total in (("paths", 39), ("attributes", 3195)):
        for kind in ("css", "xpath"):
            result = now[name][kind]
            if result != saved["after"][name][kind] or result["matched"] != total or result["wrong_indices"]:
                raise ValueError(f"{kind} {name} changed")
    print("Verified 3,195 attributes and 39 generated paths each for CSS and XPath")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
