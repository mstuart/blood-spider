"""Read the same JSONL HTML stream as spider batch css title."""
import json
import sys

mode = sys.argv[1]
if mode == "scrapling":
    from scrapling import Selector

    def select(page):
        return Selector(page).css("title::text").getall()
elif mode == "lxml":
    from lxml.html import fromstring
    from lxml.cssselect import CSSSelector

    query = CSSSelector("title")

    def select(page):
        return [node.text_content() for node in query(fromstring(page))]
elif mode == "selectolax":
    from selectolax.lexbor import LexborHTMLParser

    def select(page):
        return [node.text() for node in LexborHTMLParser(page).css("title")]
elif mode == "scrapy":
    from scrapy import Selector

    def select(page):
        return Selector(text=page, type="html").css("title::text").getall()
else:
    raise ValueError(mode)

for line in sys.stdin.buffer:
    values = [" ".join(title.split()) for title in select(json.loads(line))]
    print(json.dumps({"ok": True, "values": values}, separators=(",", ":"), ensure_ascii=False))
