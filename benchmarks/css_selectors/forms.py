"""Compare ordered native CSS IDs with Chromium on static form controls."""

import argparse
import json
from pathlib import Path
import subprocess

from run import ORACLE, ROOT, compare

PAGES = [
    """<!doctype html><html><body>
    <form id="box">
      <input id="mixed" type="checkbox" indeterminate>
      <input id="checked" type="CHECKBOX" checked indeterminate="false">
      <input id="plain" type="checkbox">
      <input id="text" type="text" indeterminate>
    </form>
    <form id="status">
      <progress id="loading" type="checkbox"></progress>
      <progress id="ready" value="0"></progress>
      <input id="radio" type="radio">
    </form>
    <p id="literal" class="state:indeterminate" data-k=":indeterminate"> </p>
    </body></html>""",
    """<!doctype html><html><body>
    <form id="choices">
      <input id="one" type="radio" name="shipping">
      <input id="two" type="radio" name="shipping">
      <input id="agree" type="checkbox" indeterminate="true">
      <input id="guest" type="checkbox" checked>
    </form>
    <form id="selected">
      <input id="first" type="radio" name="shipping" checked>
      <input id="last" type="radio" name="shipping">
      <progress id="waiting">Waiting</progress>
    </form>
    </body></html>""",
]
SELECTORS = [
    ":indeterminate", "input:INDETERMINATE", r"input:\69 ndeterminate",
    "input[type=checkbox]:indeterminate", "input:checked:indeterminate",
    "input:not(:indeterminate)", "input:is(:checked,:indeterminate)",
    "input:indeterminate + input", "input:nth-child(1 of :indeterminate)",
    "form:has(> :indeterminate)", "form:not(:has(input:indeterminate))",
    "input[type=radio]:indeterminate", "progress:indeterminate",
    ":empty:indeterminate", ":indeterminate:empty",
    "[indeterminate]", "input:checked", "[data-k=':indeterminate']", r".state\:indeterminate",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--chromium", help="local Chromium executable (default Playwright)")
    args = parser.parse_args()
    oracle = json.loads(subprocess.check_output(
        ["node", "-e", ORACLE], input=json.dumps([PAGES, SELECTORS, args.chromium]),
        text=True, timeout=40, cwd=ROOT / "docs",
    ))
    result = compare(args.binary, SELECTORS, PAGES, oracle["values"], [])
    print(json.dumps({"chromium": oracle["version"], **result}, indent=2))
    raise SystemExit(bool(result["errors"]))


if __name__ == "__main__":
    main()
