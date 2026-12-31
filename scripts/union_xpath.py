"""Compare native XPath unions with lxml, including positions and duplicate values."""

from itertools import product
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from lxml import html


def compare(binary, document, path):
    root = html.fromstring(document)
    path.write_text(document, encoding="utf-8")
    branches = [
        "//p", "//a[@id]", "//a[not(@hidden)]", "//p[1]", "//p[last()]",
        "//a[contains(@data-key,'é|x')]", "//section/p", "//absent",
        "//section/*[@id][2]", "//section//a[starts-with(@id,'a')]",
    ]
    checks = 0
    for a, b in product(branches, repeat=2):
        for suffix in ("", "/@id"):
            selector = f"{a}{suffix} | {b}{suffix}"
            expected = root.xpath(selector)
            if not suffix:
                expected = [item.text_content() for item in expected]
            result = subprocess.run(
                [binary, "extract", path, "--xpath", selector, "--values"],
                timeout=10, capture_output=True, encoding="utf-8",
            )
            assert result.returncode == int(not expected), (selector, result)
            assert json.loads(result.stdout) == expected, (selector, expected, result.stdout)
            checks += 1
    for selector in ["//p|", " | //a", "//a|//p/@id", "//p/@src | //a/@id", "//*||//p"]:
        result = subprocess.run(
            [binary, "extract", path, "--xpath", selector, "--values"],
            timeout=10, capture_output=True,
        )
        assert result.returncode == 2 and not result.stdout, (selector, result)
    return checks


if __name__ == "__main__":
    markup = """<main><section><p id="p">Repeated</p><p>Other</p><a id="a1" hidden>One</a>
    <a id="a2" data-key="é|x">Two</a><section><a id="b">Three</a><p id="q">Repeated</p></section>
    </section><section><a>Four</a><p id="r">Repeated</p><p id="s">Last</p></section></main>"""
    with TemporaryDirectory() as tmp:
        total = compare(Path(sys.argv[1]).resolve(strict=True), markup, Path(tmp) / "fixture.html")
        print(f"Verified {total} native unions against lxml and five invalid selectors")
