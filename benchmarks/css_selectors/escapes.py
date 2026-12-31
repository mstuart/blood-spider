"""Compare Chromium CSS.escape() with direct extraction, saved plans and the shell."""

import argparse
from html import escape
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
# A CSS parser decodes an orphan trailing backslash as U+FFFD. Include
# collisions so trimming an escaped space can silently select the wrong node.
NAMES = [
    "fare", "fare ", "fare  ", "fare\t", "fare�", "fare �",
    "fare\\", "fare\\ ", "fare\\�", "fare\\\\", "fare\\\\ ", "fare\\\\�",
    "1", "-7日", "区:分", "区:分 ", "a::text", "x::attr(id)", """a'"[] #.,""",
]
IDS_ONLY = ["fare\u00a0", "fare\u2003"]
ORACLE = """
const {chromium} = require('playwright');
(async () => {
  const [html, names, idsOnly, executablePath] = JSON.parse(require('fs').readFileSync(0,'utf8'));
  const browser = await chromium.launch({executablePath: executablePath || undefined});
  try {
    const page = await browser.newPage({javaScriptEnabled:false, offline:true});
    await page.setContent(html);
    const rows = await page.evaluate(([names, idsOnly]) => {
      const selectors = [...names, ...idsOnly].map(s => '#' + CSS.escape(s));
      selectors.push(...names.map(s => '.' + CSS.escape(s)));
      for (const s of ['fare ', 'fare  ', 'fare\\\\', 'fare\\\\ ']) {
        selectors.push('#' + CSS.escape(s) + '  ');
      }
      return selectors.map(css =>
        [css, Array.from(document.querySelectorAll(css), n => n.dataset.key)]);
    }, [names, idsOnly]);
    console.log(JSON.stringify({chromium:browser.version(), rows}));
  } finally {
    await browser.close();
  }
})();
"""


def run(binary, *args, commands=None):
    return subprocess.run([binary, *args], input=commands, capture_output=True,
                          encoding="utf-8", timeout=10)


def compare(binary, html, rows, directory):
    page = directory / "fixture.html"
    plan = directory / "query.json"
    page.write_text(html, encoding="utf-8")
    commands = "".join(f"css {css}\n" for css, _ in rows) + "quit\n"
    shell = run(binary, "shell", page, commands=commands)
    lines = shell.stdout.splitlines()
    errors = []
    for i, (css, expected) in enumerate(rows):
        plan.write_text(json.dumps({"steps": [{"css": css + "::attr(data-key)"}]}), encoding="utf-8")
        direct = run(binary, "extract", page, "--css", css, "--values")
        query = run(binary, "query", page, "--query", plan)
        values = json.loads(direct.stdout) if direct.returncode in (0, 1) and direct.stdout else None
        actual = {
            "extract": values if direct.returncode == (0 if values else 1) else None,
            "query": json.loads(query.stdout).get("values") if query.returncode == 0 else None,
            "shell": json.loads(lines[i]).get("values") if shell.returncode == 0 and len(lines) == len(rows) else None,
        }
        for mode, values in actual.items():
            if values != expected:
                errors.append({"mode": mode, "css": css, "expected": expected, "actual": values})
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--chromium", help="local Chromium executable (default Playwright)")
    args = parser.parse_args()
    html = "<!doctype html><html><body>" + "".join(
        f'<i id="{escape(name)}" class="{escape(name) if i < len(NAMES) else ""}" data-key="k{i}">k{i}</i>'
        for i, name in enumerate(NAMES + IDS_ONLY)
    ) + "</body></html>"
    oracle = json.loads(subprocess.check_output(
        ["node", "-e", ORACLE], input=json.dumps([html, NAMES, IDS_ONLY, args.chromium]),
        text=True, timeout=40, cwd=ROOT / "docs",
    ))
    with TemporaryDirectory() as tmp:
        errors = compare(args.binary.resolve(), html, oracle["rows"], Path(tmp))
    total = len(oracle["rows"]) * 3
    print(json.dumps({"chromium": oracle["chromium"], "matches": total - len(errors),
                      "total": total, "errors": errors}, indent=2))
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    main()
