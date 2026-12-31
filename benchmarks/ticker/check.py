"""Compare list consistency on the browser regression suite's local ticker."""

from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import sys

from scrapling import Selector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_collections import fixture  # noqa: E402


def coherent(values):
    return (len(values) == 100 and isinstance(values[0], str)
            and values[0].isdigit() and len(set(values)) == 1)


def main():
    run = subprocess.run(
        ["node", "benchmarks/ticker/sample.mjs"], cwd=ROOT, check=True, timeout=90,
        input=fixture("/ticker", ""), stdout=subprocess.PIPE, encoding="utf-8",
    )
    report = json.loads(run.stdout)
    samples = report["samples"]
    if len(samples) != 10:
        raise SystemExit("Expected ten rounds")
    for sample in samples:
        page = Selector(sample["html"])
        sample["scrapling"] = [page.css("i::text").getall(), page.css("i::attr(data-tick)").getall()]
        if sample["scrapling"][0] != sample["scrapling"][1]:
            raise SystemExit("Saved DOM text and attribute lists disagree")

    print(f'Playwright Core {report["playwright"]}, Scrapling {version("scrapling")}')
    passed = True
    for key, name in [("spider", "Spider live"), ("playwright", "Playwright live"),
                      ("scrapling", "Scrapling saved DOM")]:
        for index, field in enumerate(("text", "data-tick")):
            batches = [sample[key][index] for sample in samples]
            count = sum(map(coherent, batches))
            changed = len({batch[0] for batch in batches if batch}) > 1
            print(f"{name} {field}: {count}/10 consistent, changed={changed}")
            passed &= count == 10 and changed
    if not passed:
        raise SystemExit("Missing, mixed or static ticker values")


if __name__ == "__main__":
    main()
