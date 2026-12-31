# Blood Spider for Python

Requires Python 3.10+ and a trusted Spider 0.38 executable. From the Blood Spider repository root, run `python3 -m pip install ./bindings/python` in a virtual environment. Set `SPIDER_BIN` to the absolute CLI path or put `spider` on PATH.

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

## Read embedded JSON-LD

These methods require a CLI that lists `batch jsonld` in `spider --help`. Use `jsonld` for one saved HTML string or `jsonld_many` for a batch. Pass `type_name` to include matching objects inside other objects. Omit it for root objects and graph members.

```python
from blood_spider import Spider

html = '<script type="application/ld+json">{"offers":{"@type":"Offer","price":9.25}}</script>'
partial = '<script type="application/ld+json">bad</script>' + html
for page in Spider().jsonld_many([html, partial], type_name="Offer"):
    if page.error:
        print(page.error)
        continue
    report = page.unwrap()
    print(page.ok, report.items[0].pointer, report.issues)
```

Both reports contain an offer at `/offers`. The second has `ok=False` and an `invalid_json` issue for script 1. A page without matches also has `ok=False` and retains its report. Check `report.issues` before importing values. Python decodes JSON-LD fractions as `decimal.Decimal` and integers as `int`.

## Reuse a JSON-LD worker

When saved articles arrive in batches, choose a type once for the session. The first batch below prints `/story` for a complete report and `invalid_json` for a broken script. The next call prints `/story` again.

```python
from blood_spider import Spider

html = '<script type="application/ld+json">{"story":{"@type":"NewsArticle","headline":"Ferry returns"}}</script>'
partial = '<script type="application/ld+json">bad</script>' + html
with Spider().jsonld_session(type_name="NewsArticle") as session:
    for page in session.jsonld_many([html, partial]):
        if page.error:
            print(page.error)
        elif page.ok:
            print(page.unwrap().items[0].pointer)
        else:
            for issue in page.unwrap().issues:
                print(issue.reason)
    print(session.jsonld(html).items[0].pointer)
```

Use `with` to check the worker's exit status across all calls on normal completion. A rejected page sets `page.error` in a batch. For a single page, catch `SpiderError` inside the block to continue after a rejection. A timeout or invalid reply ends the session.

## Reuse a Markdown worker

Open one worker when saved pages arrive in batches. The first call below produces `# Routes` and a newline. The second returns two results, one with `Bay` and one with empty Markdown.

```python
from blood_spider import Spider

with Spider().markdown_session(main=True) as session:
    print(session.markdown("<nav>Menu</nav><main><h1>Routes</h1></main>"))
    for page in session.markdown_many(["<p>Bay</p>", "<nav>Menu</nav>"]):
        print(page.value, page.error)
```

Omit `main=True` to include the menu. Close the worker to check its final status.

## Reuse a link resolver

For several batches of saved pages, open an archive session. The same offline worker resolves each relative link against that page's original URL.

```python
from blood_spider import Spider

html = '<a href="next">Next</a>'
with Spider().archive_session() as session:
    print(session.links(html, "https://example.org/docs/"))
    pages = [{"url": "https://example.net/news/", "html": html}]
    for page in session.archive_links(pages):
        print(page.error or page.value)
```

The first call resolves `https://example.org/docs/next` and the second resolves `https://example.net/news/next`. An invalid URL produces a page error in a batch and leaves the worker usable. Send one batch at a time, with at most 1,000 pages and 16 MiB of encoded input per call. Closing the session checks the exit status against all replies.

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
