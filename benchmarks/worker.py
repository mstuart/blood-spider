"""One process per library and fixture. JSON output is outside the timed region."""
import json
import sys
from pathlib import Path
from time import perf_counter_ns

engine, path, mode, count = sys.argv[1:]
html = Path(path).read_text(encoding="utf-8")
css = "article.product a.title"
if engine == "Scrapling":
    from scrapling.parser import Selector
    query = css + ("::text" if mode == "text" else "::attr(href)")

    def extract():
        return Selector(html).css(query).getall()

elif engine == "Beautiful Soup":
    from bs4 import BeautifulSoup

    def extract():
        nodes = BeautifulSoup(html, "lxml").select(css)
        return [el.get_text() if mode == "text" else el["href"] for el in nodes]

elif engine == "lxml":
    from lxml.html import fromstring

    def extract():
        nodes = fromstring(html).cssselect(css)
        return [el.text_content() if mode == "text" else el.get("href") for el in nodes]

else:
    raise ValueError(engine)

for _ in range(int(count)):
    start = perf_counter_ns()
    values = extract()
    elapsed = perf_counter_ns() - start
    print(json.dumps([elapsed, values], ensure_ascii=False))
