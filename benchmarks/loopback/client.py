import json
import sys
from urllib.request import urlopen
from scrapling.parser import Selector

origin = sys.argv[1]
assert origin.startswith("http://127.0.0.1:")


def read(path):
    with urlopen(origin + path, timeout=10) as response:
        return response.read().decode()


assert read("/robots.txt") == "User-agent: *\nAllow: /\n"
links = Selector(read("/")).css("a::attr(href)").getall()
values = []
for path in links:
    values.extend(Selector(read(path)).css("article.product a.title::text").getall())
print(json.dumps(values, ensure_ascii=False))
