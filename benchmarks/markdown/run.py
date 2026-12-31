"""Compare documentation structure after HTML to Markdown to HTML conversion."""

import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from bs4 import BeautifulSoup
from markdown_it import MarkdownIt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cases import CASES


PARSER = MarkdownIt("commonmark", {"html": False}).enable("table")
FIELDS = ("code", "languages", "headings", "links", "tables")
PACKAGES = ("beautifulsoup4", "markdown-it-py", "markdownify", "html2text")
PEERS = ("pandoc", "markdownify", "markdownify_callback", "html2text")


def label(pre):
    """Read conventional class names for Markdownify's optional callback."""
    for node in (pre.find("code"), pre):
        if node:
            for word in node.get("class", []):
                match = re.fullmatch(r"(?:language|lang)-([A-Za-z0-9][A-Za-z0-9_.+#-]*)", word)
                if match:
                    return match[1]
    return ""


def text(node):
    return " ".join(node.get_text().split())


def structure(html, expected_labels=None):
    doc = BeautifulSoup(html, "html.parser")
    blocks = doc.find_all("pre")
    if expected_labels is None:
        # The renderer emits a language-* class for the first fence info word.
        expected_labels = [label(pre) for pre in blocks]
    if len(expected_labels) != len(blocks):
        raise ValueError("A source fence needs exactly one label (possibly empty)")
    return {
        "code": [pre.get_text().removesuffix("\n") for pre in blocks],
        "languages": expected_labels,
        "headings": [[h.name, text(h)] for h in doc.find_all(re.compile("^h[1-6]$"))],
        "links": [[text(a), a["href"], a.get("title", "")] for a in doc.find_all("a", href=True)],
        "tables": [[[[cell.name, text(cell)] for cell in row.find_all(["th", "td"])]
                    for row in table.find_all("tr")] for table in doc.find_all("table")],
    }


def encode_parentheses(links):
    # Sensitivity check only. A server can distinguish literal and encoded delimiters.
    return [[name, href.replace("(", "%28").replace(")", "%29"), title]
            for name, href, title in links]


def score(outputs):
    if set(outputs) != set(CASES):
        raise ValueError("Missing or unexpected sample")
    misses = {name: [] for name in FIELDS}
    encoded_matches = 0
    for name, (labels, html) in CASES.items():
        target = structure(html, labels)
        if not all(target.values()) or not any(labels):
            raise ValueError(f"Empty reference category on {name}")
        got = structure(PARSER.render(outputs[name]))
        if encode_parentheses(target["links"]) == encode_parentheses(got["links"]):
            encoded_matches += 1
        for field in FIELDS:
            if target[field] != got[field]:
                misses[field].append(name)
    return {"passed": {key: len(CASES) - len(failed) for key, failed in misses.items()},
            "missed": misses, "links_with_encoded_parentheses": encoded_matches}


def run(command, html=None):
    return subprocess.check_output(command, text=True, encoding="utf-8", input=html, timeout=10)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(paths):
    from html2text import HTML2Text
    from markdownify import markdownify

    report = {
        "cases_sha256": digest(Path(__file__).with_name("cases.py")),
        "driver_sha256": digest(Path(__file__)),
        "packages": {pkg: version(pkg) for pkg in PACKAGES},
        "pandoc": run(["pandoc", "--version"]).splitlines()[0],
        "builds": {}, "outputs": {key: {} for key in PEERS},
    }
    outputs = report["outputs"]
    for i, exe in enumerate(paths):
        exe = exe.resolve(strict=True)
        key = f"spider_{i + 1}"
        report["builds"][key] = {"version": run([exe, "--version"]).strip(), "sha256": digest(exe)}
        outputs[key] = {}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "sample.html")
            for name, (_, html) in CASES.items():
                path.write_text(html, encoding="utf-8")
                outputs[key][name] = run([exe, "markdown", path])
        if digest(exe) != report["builds"][key]["sha256"]:
            raise ValueError("Spider binary changed during measurement")
    for name, (_, html) in CASES.items():
        outputs["pandoc"][name] = run(["pandoc", "--sandbox", "--from=html", "--to=gfm",
                                       "--wrap=none"], html)
        outputs["markdownify"][name] = markdownify(html)
        outputs["markdownify_callback"][name] = markdownify(html, code_language_callback=label)
        converter = HTML2Text()
        converter.body_width = 0
        outputs["html2text"][name] = converter.handle(html)
    report["scores"] = {key: score(values) for key, values in outputs.items()}
    return report


def verify(report):
    if digest(Path(__file__)) != report["driver_sha256"]:
        raise ValueError("Driver mismatch")
    if digest(Path(__file__).with_name("cases.py")) != report["cases_sha256"]:
        raise ValueError("Fixture mismatch")
    for package in ("beautifulsoup4", "markdown-it-py"):
        if version(package) != report["packages"][package]:
            raise ValueError(f"Parser version mismatch for {package}")
    builds = report["builds"]
    outputs = report["outputs"]
    if not builds or set(builds) != {f"spider_{i + 1}" for i in range(len(builds))}:
        raise ValueError("Unexpected build inventory")
    if set(outputs) != set(PEERS) | set(builds):
        raise ValueError("Missing converters")
    if report["scores"] != {key: score(values) for key, values in outputs.items()}:
        raise ValueError("Recorded scores disagree with the saved Markdown")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--spider", nargs="+", type=Path, help="one or more local builds in order")
    group.add_argument("--verify", type=Path, help="rescore the recorded Markdown")
    args = cli.parse_args()
    if args.verify:
        data = json.loads(args.verify.read_text(encoding="utf-8"))
        verify(data)
        print(json.dumps(data["scores"], indent=2))
    else:
        print(json.dumps(measure(args.spider), indent=2, ensure_ascii=False))
