# Blood Spider for Python

Requires Python 3.10+ and a trusted Spider 0.16 executable. From the Blood Spider repository root, run `python3 -m pip install ./bindings/python` in a virtual environment. Set `SPIDER_BIN` to the absolute CLI path or put `spider` on PATH.

```python
from blood_spider import Spider

spider = Spider(timeout=30)
assert spider.css("<h1>News</h1>", "h1") == ["News"]
for page in spider.markdown_many(["<p>Hello</p>", ""]):
    print(page.error or page.value)
```

Use `css`, `xpath`, `links`, `article` or `markdown` on an HTML string. Add `_many` and supply an iterable of strings to share one subprocess across a batch. Check each result's `ok`, `value` and `error`. A rejected single page or failed process raises `SpiderError`. No network access is needed for extraction.

Run `python3 -m unittest discover -s tests` from this directory. See the [integration guide](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md) for examples and limits.

## Extract typed rows

With `html` set to the contents of `examples/original.html`, run this from the repository root after importing `Spider`.

```python
rows = Spider().extract(html, schema="examples/product.json")
```

Read the price from `rows[0].data["price"]`. Check the row’s `status` for fields that need review. Use `extract_many` for multiple pages. See [how to detect changes with a baseline](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md#check-typed-rows-against-a-saved-page).
