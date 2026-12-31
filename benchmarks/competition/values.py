"""Measure one-shot list extraction. Every trial reads UTF-8 and returns JSON bytes."""
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from lxml.html import fromstring
from scrapling import Selector


def measure(binary):
    expected = [f'Café "{i % 597}" & milk' for i in range(1000)]
    css = "ul.results a.title"
    with TemporaryDirectory() as tmp:
        file = Path(tmp, "titles.html")
        file.write_text('<a class="title">decoy</a><ul class="results">' +
                        "".join(f'<li><a class="title">{v.replace("&", "&amp;")}</a></li>'
                                for v in expected) + "</ul>", encoding="utf-8")
        cmd = [binary, "extract", file, "--css", css]
        cases = {
            "spider": lambda: subprocess.check_output(cmd, timeout=10),
            "scrapling": lambda: json.dumps(Selector(file.read_text(encoding="utf-8"))
                .css(css + "::text").getall(), ensure_ascii=False, separators=(",", ":")).encode(),
            "lxml": lambda: json.dumps([a.text_content() for a in
                fromstring(file.read_text(encoding="utf-8")).cssselect(css)],
                ensure_ascii=False, separators=(",", ":")).encode(),
        }
        if b"--values" in subprocess.check_output([binary, "--help"], timeout=10):
            cases["spider_values"] = lambda: subprocess.check_output(cmd + ["--values"], timeout=10)
        samples = {key: [] for key in cases}
        sizes = {}
        for trial in range(13):
            order = list(cases)
            start = trial % len(order)
            for name in order[start:] + order[:start]:
                before = perf_counter_ns()
                payload = cases[name]()
                elapsed = perf_counter_ns() - before
                values = json.loads(payload)
                if name == "spider":
                    if not all(row["ok"] and row["key"] == str(i) for i, row in enumerate(values)):
                        raise ValueError("invalid direct selection")
                    values = [row["data"]["value"] for row in values]
                if values != expected:
                    raise ValueError(f"incorrect list from {name}")
                if trial:
                    samples[name].append(elapsed)
                sizes[name] = len(payload)
        return {k: dict(exact=len(expected), output_bytes=sizes[k], ns=v,
                        median_ms=round(median(v) / 1e6, 4)) for k, v in samples.items()}


if __name__ == "__main__":
    print(json.dumps(measure(Path(sys.argv[1]).resolve(strict=True))))
