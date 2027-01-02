# Blood Spider for Python

Use Python 3.10 or later in a virtual environment. The platform wheels include the Python client and the native CLI.

```sh
python -m pip install blood-spider
blood-spider --version
```

For the portable `py3-none-any` client wheel, [install the CLI](https://github.com/mstuart/blood-spider#install-the-cli) from the same release and put `spider` on your `PATH`.

For unreleased features such as [article sessions](#reuse-an-article-worker), [build the CLI](https://github.com/mstuart/blood-spider#build-and-run) and install the client from the same checkout. Run these commands from the repository root in a fresh virtual environment.

```sh
python -m pip install ./bindings/python
export SPIDER_BIN="$PWD/spider"
```

Use a trusted executable. To override `SPIDER_BIN` for one client, pass its absolute path to `Spider(binary=...)`. Try the client on a saved HTML string.

```python
from blood_spider import Spider

spider = Spider(timeout=30)
assert spider.css("<h1>News</h1>", "h1") == ["News"]
for page in spider.markdown_many(["<p>Hello</p>", ""]):
    print(page.error or page.value)
```

For a news story, use `prose` to read just the body. Use `article` when you also need the headline and metadata. With Spider 0.39 or later, you can keep a prose worker open for multiple batches.

```python
from blood_spider import Spider

html = '<article><h1>Ferries</h1><p>The ferry leaves the <b>east pier</b> every half hour.</p></article>'
with Spider().prose_session(markdown=True, large_file=True) as reader:
    for result in reader.prose_many([html, ""]):
        if result.error:
            print("Rejected", result.error)
        elif result.ok:
            print(result.value)
        else:
            print("No article body")
```

Use `spider.markdown(html, main=True)` to omit likely navigation and other surrounding content. For malformed HTML, try `spider.css(html, "li", repair_html=True)` or `spider.xpath(html, "//li", repair_html=True)`. Repair can change which duplicate attribute wins. The same keywords work on the corresponding `_many` methods. Empty Markdown retains `value=""` with `ok=False`. A selector with no matches returns `[]` with `ok=True`.

To omit likely menus, filters and action links, call `spider.collection(html, filter_controls=True)` or `spider.collection_many(pages, filter_controls=True)`. Compare a sample with the default output. Filtering can remove a useful link styled as a button.

Use `css`, `xpath`, `links`, `article`, `collection`, `prose` or `markdown` on an HTML string. Add `_many` and supply an iterable of strings to share one subprocess across a batch. Check each result's `ok`, `value` and `error`. No network access is needed for extraction.

When a single-page call or `page.unwrap()` raises `SpiderError`, check `error.page_error` for the same reason you would see in a batch, such as `"limit"`. Process failures and invalid replies leave it `None`.

For saved pages with different base URLs, call `spider.archive_links(pages)` with dictionaries with exactly two strings, `url` and `html`. Each result contains same-origin links or a page error in input order. Spider resolves links offline.

Run `python3 -m unittest discover -s tests` from this directory. See the [integration guide](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md) for examples and limits.

## Reuse an article worker

Use `article_many` for one group of saved pages. If you have several groups, open `article_session` once. Run this example from the repository root with the Python client and CLI from this checkout.

```python
from pathlib import Path
from blood_spider import Spider

html = Path("examples/marsh-update.html").read_text(encoding="utf-8")
with Spider().article_session(resolve_streams=True) as reader:
    print(reader.article(html).author)
    for page in reader.article_many(["", html]):
        if page.error:
            print("Rejected", page.error)
        elif page.ok:
            print(page.unwrap().blocks)
        else:
            print("No story")
```

Expect `Rowan Reed`, `No story` and `4` on separate lines. The first item in the batch has an empty body. The second has four paragraphs.

`resolve_streams=True` retries empty bodies using fragments in the saved HTML. It runs no JavaScript. You can use the same option on `Spider().article` and `Spider().article_many`. The default is off. Choose options when you open the session. The `with` block closes the worker.

## Stream live pages

Call `crawl_pages` to start one `spider crawl --stream` process. This method makes network requests. Supply a trusted HTTP or HTTPS URL you have permission to crawl. HTTPS uses curl 8.4 or later unless you configure the HTTPS helper.

For IPv4, use four decimal numbers without leading zeros, as in `127.0.0.1`. The client rejects shorthand such as `127.1` before starting Spider.

Replace the example URL with a catalog that links to products through `a.product`.

```python
from blood_spider import Spider

url = "https://example.org/catalog/"
with Spider(timeout=30).crawl_pages(
    url, follow="a.product", depth=1, limit=25, request_timeout_ms=5000,
) as pages:
    for page in pages:
        print(page.depth, page.status, page.url, len(page.html))
```

The iterator yields a `CrawlPage` for the seed at depth 0, then each accepted product page at depth 1 in discovery order. Each page carries the final URL, HTTP status, and decoded HTML. The CLI enforces same-origin navigation, robots rules, and deduplication. Omit `follow` to follow links on `a` and `area` elements. The optional CSS selector accepts up to 512 UTF-8 bytes. Set `depth` from 0 to 32 (default 2) and `limit` from 1 to 1,000 page attempts including the seed (default 50).

Exhaust the iterator to check completion. A nonzero exit raises `SpiderError` even if the CLI already returned pages. A malformed reply or timeout also raises `SpiderError` and stops the crawl. Each `next()` has its own timeout in seconds, including the final wait for process exit. Time spent processing a page doesn't count. Python reads one bounded record at a time, with up to 2 MiB of HTML per page and 1 MiB of diagnostics per crawl.

Set `request_timeout_ms` on `crawl_pages`, `crawl_articles` or `crawl_collections` to pass the CLI’s `--timeout-ms` option. It accepts an integer from 1 to 120,000 milliseconds. Omit it to keep the CLI default. In the example, each request has a five-second timeout and Python waits up to 30 seconds for the next record. Retries, delays and skipped pages can all contribute to that wait.

Use one consumer per crawl stream. If you break out of the loop or raise an exception, leaving `with` cancels the remaining crawl and waits for the CLI to stop. You can also call `pages.close()` from another thread to interrupt a waiting `next()`. The waiting call raises `StopIteration` and `close()` waits for cleanup. Early cancellation skips the final status check. On Windows, an HTTPS request already running in curl can continue until its own deadline.

## Stream articles and collections

Use `crawl_articles` for stories and `crawl_collections` for directories, schedules, or lists. Each call starts one live crawl. Spider extracts text before sending results to Python. Both methods accept the same `follow`, `depth`, `limit`, and [scheduling options](#schedule-concurrent-requests) as `crawl_pages`.

Replace the URLs and selectors with ones for sites you have permission to crawl.

```python
from blood_spider import Spider

spider = Spider(timeout=30)
with spider.crawl_articles("https://example.org/news/", follow="a.story", depth=1) as stories:
    for story in stories:
        print(story.source, story.article.title, story.article.text)

with spider.crawl_collections("https://example.org/routes/", depth=0, filter_controls=True) as lists:
    for listing in lists:
        print(listing.source, listing.collection.region, listing.collection.text)
```

An `ArticleStream` yields `CrawlArticle` records with an `Article` in `article`. A `CollectionStream` yields `CrawlCollection` records with a `Collection` in `collection`. The `source` is the final same-origin URL after redirects. A publisher's `article.canonical` can point elsewhere. Only collections accept `filter_controls=True`, which removes likely controls from the text. Use `follow` to choose which links to visit.

Pages with no matching text still count toward the attempt limit and can lead to other pages. The first result can come from a child even when the seed has no text. Each `next()` timeout includes the wait across skipped pages. Exhaust the iterator to check the exit status. If no page yields text, the CLI exits with code 1 and Python raises `SpiderError`. Leaving the context early cancels the crawl.

## Schedule concurrent requests

Use a window when you have permission to send concurrent requests without a delay. Run this example against a local HTTP site that links to several pages. Replace the port if needed.

```python
from blood_spider import Spider

with Spider().crawl_pages(
    "http://127.0.0.1:8000/", depth=1, limit=65,
    jobs=4, window=16, delay_ms=0, retries=0, rolling=True,
) as pages:
    for page in pages:
        print(page.depth, page.status, page.url)
```

Spider fetches up to four pages at once and starts more requests as slots open. Pages still arrive in discovery order, so a slow first child can hold up later results. A positive crawl delay in `robots.txt` forces one request at a time.

Omit the scheduling options to keep the CLI defaults of 2 jobs, a 250 ms delay, and 2 retries. You can set `jobs` from 1 to 16, `delay_ms` from 0 to 60,000, and `retries` from 0 to 5. Every `window` requires explicit `delay_ms=0` and `retries=0`. Set it to at least `jobs`, up to 16 for HTTP or 64 for HTTPS.

For a fixed window, omit both rolling options. Spider waits for the whole window before emitting its pages. For HTTP, choose `rolling=True` to share a connection pool or `rolling_per_worker=True` to let each worker keep its own connection. Choose only one.

For any HTTPS window, create the client with `Spider(https_pool="/absolute/path/to/spider-pool")`. Replace the path with your matching [HTTPS helper](https://github.com/mstuart/blood-spider/blob/main/docs/https.md). Choose a trusted executable yourself. It runs with your permissions and receives full URLs. The client uses it only for HTTPS crawls. HTTPS supports `rolling=True` with a window from `jobs` through 64. See [rolling schedules](https://github.com/mstuart/blood-spider/blob/main/docs/rolling.md) for buffering and failure behavior.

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

Use `Spider().jsonld_lines(pages, type_name="Offer")` to keep the original JSON reply for each saved page, including partial reports, empty reports and errors. It returns a list of strings in input order without the final line feeds. This also works for numeric identifiers longer than Python’s integer conversion limit. In a session, use `session.jsonld_lines(pages)` with the worker’s fixed type filter.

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

Use `with` to check the worker's exit status across all calls on normal completion. A rejected page sets `page.error` in a batch. For a single page, catch `SpiderError` inside the block. Continue after a page rejection and re-raise the exception if `error.page_error is None`. A timeout or invalid reply ends the session.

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

## Read a mixed layout

Try `focus=True` when a page mixes instructions, tables, and recommendations. The experimental reader uses a layout model built into Spider. For a saved page, it runs offline without extra dependencies.

Run this example from the repository root after installing the client and setting `SPIDER_BIN`.

```python
from pathlib import Path

from blood_spider import Spider

html = Path("examples/harbor-guide.html").read_text(encoding="utf-8")
client = Spider()
print(client.markdown(html, main=True))

with client.markdown_session(focus=True) as session:
    for result in session.markdown_many([html, ""]):
        if result.error:
            print("Rejected", result.error)
        elif result.ok:
            print(result.value)
        else:
            print("Empty Markdown")
```

Compare the boarding points in both outputs. The blank page produces `Empty Markdown`. The model can omit image labels or words inside a sentence. If a value matters to your application, extract it with a selector.

Use `client.markdown(html, focus=True)` for a single page or `client.markdown_many(pages, focus=True)` for a batch. Passing both `main=True` and `focus=True` raises `ValueError`.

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

### Keep exact prices

Typed extraction uses Python `float` for fractional prices. Two prices can round to the same value. Use `extract_lines` for the original CLI digits, then parse the price with `Decimal` if you need to calculate with it. This example uses the repository’s product schema.

```python
import json
from decimal import Decimal
from pathlib import Path
from blood_spider import Spider

template = Path("examples/original.html").read_text(encoding="utf-8")
prices = ["123456789012345.68", "123456789012345.69"]
pages = [template.replace("29.00", price) for price in prices]
for line in Spider().extract_lines(pages, schema="examples/product.json"):
    reply = json.loads(line, parse_float=Decimal)
    if reply["ok"]:
        print(reply["rows"][0]["data"]["price"])
```

Each string contains one validated reply in page order without its final line feed. Check `error` for a rejected page. If a reply has `rows` and `ok` is false, inspect each row’s `status` before using its data. The same rules apply to `session.extract_lines(pages)` on an extraction worker. Both lines methods can share a session with their typed counterparts. Closing the worker checks the exit status across all replies.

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

Point `SPIDER_BIN` at the CLI itself, or use `exec` in a shell wrapper. When an offline call times out on POSIX, Python stops the worker's process group while it still owns the process ID. A helper that leaves the group or keeps a pipe open after the wrapper has been reaped can survive. On Windows only the direct child is stopped.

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

Each call accepts up to 1,000 pages and 16 MiB of encoded input including line endings. The limit per JSON string is 4 MiB and Spider accepts up to 2 MiB of HTML per page by default. For the article, collection, Markdown and prose readers, `large_file=True` raises the decoded HTML limit to 4 MiB. The encoded string must still fit in 4 MiB including quotes and escapes. Replies are capped at 64 MiB per call. The worker's diagnostic stream is limited to 1 MiB for the entire session. Invalid input is rejected before sending the batch. The timeout applies separately to each batch exchange and to closing the worker. Idle time between calls is unrestricted.

Use `with` or call `close()` explicitly. Normal close waits for the worker and checks its exit status against **all** replies, so closing can raise `SpiderError`. Process failures, protocol errors, timeouts and exceptions escaping the context stop the worker. A stopped session cannot restart. Repeated calls to `close()` are safe.
