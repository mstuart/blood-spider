"""Check both Markdown commands with two independent parsers, without Pandoc."""

import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from bs4 import BeautifulSoup
from cmarkgfm import github_flavored_markdown_to_html

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import CASES, PARSER, run, structure


def check(exe):
    errors = []
    parsers = (("markdown-it-py", PARSER.render), ("cmark-gfm", github_flavored_markdown_to_html))
    with TemporaryDirectory() as directory:
        path = Path(directory, "sample.html")
        for name, (labels, html) in CASES.items():
            expected = structure(html, labels)
            path.write_text(html, encoding="utf-8")
            for flags in ([], ["--main"]):
                output = run([exe, "markdown", path, *flags])
                for parser, render in parsers:
                    rendered = render(output)
                    # cmark-gfm puts the fence language on <pre lang="...">.
                    # markdown-it-py uses <code class="language-...">.
                    labels_out = None
                    if parser == "cmark-gfm":
                        blocks = BeautifulSoup(rendered, "html.parser").find_all("pre")
                        labels_out = [block.get("lang", "") for block in blocks]
                    got = structure(rendered, labels_out)
                    for field, values in expected.items():
                        if got[field] != values:
                            errors.append((name, flags, parser, field, got[field], values))
    if errors:
        raise ValueError(f"{len(errors)} mismatches, first: {errors[0]}")
    print(f"Matched five structural checks on {len(CASES)} pages in both modes with two Markdown parsers")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("spider", type=Path)
    check(cli.parse_args().spider.resolve(strict=True))
