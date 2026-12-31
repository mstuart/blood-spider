# Blood Spider for Python

Requires Python 3.10+ and a trusted Spider 0.34 executable. From the Blood Spider repository root, run `python3 -m pip install ./bindings/python` in a virtual environment. Set `SPIDER_BIN` to the absolute CLI path or put `spider` on PATH.

```python
from blood_spider import Spider

spider = Spider(timeout=30)
assert spider.css("<h1>News</h1>", "h1") == ["News"]
for page in spider.markdown_many(["<p>Hello</p>", ""]):
    print(page.error or page.value)
```

Use `spider.markdown(html, main=True)` to omit likely navigation and other surrounding content. For malformed HTML, try `spider.css(html, "li", repair_html=True)` or `spider.xpath(html, "//li", repair_html=True)`. Repair can change which duplicate attribute wins. The same keywords work on the corresponding `_many` methods. Empty Markdown retains `value=""` with `ok=False`. A selector with no matches returns `[]` with `ok=True`.

To omit likely menus, filters and action links, call `spider.collection(html, filter_controls=True)` or `spider.collection_many(pages, filter_controls=True)`. Compare a sample with the default output. Filtering can remove a useful link styled as a button.

Use `css`, `xpath`, `links`, `article`, `collection` or `markdown` on an HTML string. Add `_many` and supply an iterable of strings to share one subprocess across a batch. Check each result's `ok`, `value` and `error`. A rejected single page or failed process raises `SpiderError`. No network access is needed for extraction.

For saved pages with different base URLs, call `spider.archive_links(pages)` with dictionaries with exactly two strings, `url` and `html`. Each result contains same-origin links or a page error in input order. Spider resolves links offline.

Run `python3 -m unittest discover -s tests` from this directory. See the [integration guide](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md) for examples and limits.

## Extract typed rows

With `html` set to the contents of `examples/original.html`, run this from the repository root after importing `Spider`.

```python
rows = Spider().extract(html, schema="examples/product.json")
```

Read the price from `rows[0].data["price"]`. Check the row’s `status` for fields that need review. Use `extract_many` for multiple pages. See [how to detect changes with a baseline](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md#check-typed-rows-against-a-saved-page).

## Check several approved layouts

Follow the [layout guide](https://github.com/mstuart/blood-spider/blob/main/docs/memory.md) to record and approve the two example layouts. Replace `layouts.json` with the path to that trusted memory file. Choose exactly one schema, baseline or memory file per call.

```python
from pathlib import Path
from blood_spider import Spider

html = Path("examples/memory/changed.html").read_text(encoding="utf-8")
page, = Spider().extract_many([html], memory="layouts.json", recover_at=88)
assert [row.data["price"] for row in page.unwrap()] == [14, 19]
```

Use `extract(html, memory="layouts.json")` to review a single page. Without `recover_at`, the first price stays `None` with status `candidate`. The client rejects any reply marked `recovered` unless you set a threshold. A baseline or memory file accepts an integer threshold from 75 to 100. Extraction leaves the file unchanged.

## Reuse one extraction worker

Use a session for a sequence of calls with the same rule. This example assumes the repository root as the working directory.

```python
from pathlib import Path
from blood_spider import Spider

html = Path("examples/original.html").read_text(encoding="utf-8")
spider = Spider(timeout=30)
with spider.extract_session(schema="examples/product.json") as session:
    print(session.extract(html)[0].data["price"])
    for page in session.extract_many(["", html]):
        print(page.error or page.unwrap()[0].status)
```

Choose exactly one of `schema`, `baseline` or `memory`. A baseline or memory also accepts `recover_at` from 75 to 100. The worker starts immediately and loads the trusted file once. Keep it unchanged until the first reply confirms startup. To load a changed file, open a new session. An invalid file can surface on the first extraction or when closing an unused session.

Call one method at a time. A rejected page leaves the worker usable. `extract_many` preserves page order and returns each rejection in `page.error`. `extract` raises `SpiderError` for a rejected page. Both keep rows with fields that need review. Check their status before using the data.

Open a separate session in each process. If Python forks while a session is open, the child releases its copies of the pipes. Using the inherited session raises `SpiderError` in the child. Closing it there leaves the parent's worker running.

Each call accepts up to 1,000 pages and 16 MiB of encoded input including line endings. The limit per JSON string is 4 MiB and Spider accepts up to 2 MiB of HTML per page. Replies are capped at 64 MiB per call. The worker's diagnostic stream is limited to 1 MiB for the entire session. Invalid input is rejected before sending the batch. The timeout applies separately to each batch exchange and to closing the worker. Idle time between calls is unrestricted.

Use `with` or call `close()` explicitly. Normal close waits for the worker and checks its exit status against **all** replies, so closing can raise `SpiderError`. Process failures, protocol errors, timeouts and exceptions escaping the context stop the worker. A stopped session cannot restart. Repeated calls to `close()` are safe.
