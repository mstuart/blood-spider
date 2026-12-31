"""Compare optional and required form buttons against Chromium in both parsing modes."""

import argparse
import json
from pathlib import Path
import subprocess

from run import ORACLE, ROOT, compare

PAGES = [
    """<!DOCTYPE html><form id=f>
    <button id=a>A</button>
    <button id=b type=button required>B</button>
    <button id=c type=reset disabled>C</button>
    <button id=d type=submit>D</button>
    <button id=e type=invalid required>E</button>
    <button id=g type=menu>G</button>
    <input id=h type=hidden required>
    <textarea id=i required></textarea>
    <select id=j><option id=k>K</option></select>
    <input id=l required>
    <fieldset id=m disabled><legend id=n>
    <button id=o>O</button></legend>
    <button id=p>P</button></fieldset>
    <output id=q></output>
    <object id=r></object>
    <datalist id=s><option id=t>T</option></datalist>
    <meter id=u></meter>
    <progress id=v></progress>
    <label id=w></label>
    <custom-input id=x></custom-input>
    </form>
    <button id=y disabled required>Y</button>
    <button id=z type=button>Z</button>""",
]
SELECTORS = [
    ":optional", ":required", "button:optional", "button:optional[required]",
    "button:optional:disabled", "button:optional:default", "button:optional + button",
    "button:not(:optional)", "fieldset:has(button:optional:disabled)",
    "button:nth-child(2 of :optional)", "button:optional:nth-of-type(odd)",
    "button:is(:optional,:required)", "button:where(:optional)", "button[required]",
    ":enabled", ":disabled",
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
    results = [compare(args.binary, SELECTORS, PAGES, oracle["values"], flags)
               for flags in ([], ["--repair-html"])]
    print(json.dumps({"chromium": oracle["version"], "default": results[0], "repair": results[1]}, indent=2))
    raise SystemExit(any(result["errors"] for result in results))


if __name__ == "__main__":
    main()
