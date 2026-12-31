"""Compare document-level :scope selectors against Chromium in both parsing modes."""

import argparse
import json
from pathlib import Path
import subprocess

from run import ORACLE, ROOT, compare

PAGES = [
    """<!doctype html><html id=home lang=en>
    <head id=metadata><title id=title>Home</title></head>
    <body id=main><p id=intro>Welcome</p></body></html>""",
    """<!doctype html><!-- stored page -->
    <HTML id=shop lang=fr><head id=meta></head><body id=catalog>
    <article id=product class="state:scope" data-test=":scope">Livre</article>
    </body></HTML><!-- end -->""",
]
SELECTORS = [
    ":scope", ":SCOPE", r":\73 cope", ":root", "html:scope", ":scope:root",
    ":scope > head", ":scope > body", ":scope > body > article",
    ":scope[lang=fr]", ":scope:not([lang=fr])", ":is(:scope, article)",
    ":not(:scope)", "[data-test=':scope']", r".state\:scope",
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
