"""Emit one elapsed time and five fully materialized columns per iteration."""
import json
from pathlib import Path
import sys
from time import perf_counter_ns

engine, path, mode, count = sys.argv[1:]
html = Path(path).read_bytes().decode("utf-8")

if engine == "Scrapling":
    from scrapling.parser import Selector as parse

    def columns(doc):
        return [
            doc.css("div.slider-item strong::text").getall(),
            doc.css("div.slider-item em::text").getall(),
            doc.css("div.slider-item div.score::text").getall(),
            doc.css("div.slider-item a::attr(href)").getall(),
            doc.css("div.slider-item img::attr(src)").getall(),
        ]

elif engine == "lxml":
    from lxml.cssselect import CSSSelector
    from lxml.html import fromstring as parse

    artist, album, score, review, cover = [
        CSSSelector("div.slider-item " + css, translator="html")
        for css in ("strong", "em", "div.score", "a", "img")
    ]

    def columns(doc):
        return [
            [el.text for el in artist(doc)],
            [el.text for el in album(doc)],
            [el.text for el in score(doc)],
            [el.get("href") for el in review(doc)],
            [el.get("src") for el in cover(doc)],
        ]

else:
    raise ValueError(engine)

cached = parse(html) if mode == "reuse" else None
for _ in range(int(count)):
    start = perf_counter_ns()
    values = columns(cached if cached is not None else parse(html))
    elapsed = perf_counter_ns() - start
    print(json.dumps([elapsed, values]))
    del values
