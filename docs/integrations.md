# Use Spider from code or VS Code

The Python, Node.js and Rust clients run the local Spider CLI. Use a [live crawl](#stream-live-pages) to fetch pages. For saved documents, all three take HTML strings and use the [offline batch protocol](pages/api.md#process-saved-pages-in-a-batch). A URL or file name passed as HTML stays literal. Read a file in your program before calling a client.

## Install the CLI and client together

Choose the package for your language and [platform](pages/start.md#install-the-cli). For a one-time command, [use npx or uvx](pages/start.md#run-once-with-npx-or-uvx). The CLI packages include the native executable. They work offline after installation for saved pages. HTTPS requests need curl 8.4 or later.

For Node.js 20 or later, install from [npm](https://www.npmjs.com/package/blood-spider) in your project.

```sh
npm install blood-spider
npx blood-spider --version
```

For Python 3.10 or later, install from [PyPI](https://pypi.org/project/blood-spider/) inside a virtual environment.

```sh
python -m pip install blood-spider
blood-spider --version
```

Both packages also expose the command as `spider`. The npm archive includes all four binaries. Each platform wheel includes one.

If you download a CLI package from the [0.70.0 GitHub release](https://github.com/mstuart/blood-spider/releases/tag/v0.70.0), verify it against [CLI-SHA256SUMS.txt](https://github.com/mstuart/blood-spider/releases/download/v0.70.0/CLI-SHA256SUMS.txt).

## Choose a different executable

The Python and Node.js clients use an explicit binary path first, then `SPIDER_BIN`, then the bundled executable. Source checkouts, client-only packages, and Rust need a [separate CLI](pages/start.md#install-the-cli) on your `PATH` or an explicit path. Use a client from the same [release](https://github.com/mstuart/blood-spider/releases) as the executable. If you use [Homebrew](homebrew.md), check `spider --version` before choosing a client.

The examples below use files from the repository's `examples/` directory. For unreleased features such as [Python article sessions](#reuse-an-article-worker-in-python), [build the CLI](pages/start.md#build-the-cli) and [install the client](#python) from the same checkout. From the repository root, point the client at your build.

```sh
export SPIDER_BIN="$PWD/spider"
"$SPIDER_BIN" --version
```

Point `SPIDER_BIN` directly at the CLI. If you need a shell wrapper, finish it with `exec` so the CLI replaces the shell. This example forwards all arguments and leaves no shell waiting for the result.

```sh
#!/bin/sh
exec /opt/spider/bin/spider "$@"
```

A one-shot batch can time out even after the command exits if a helper still holds an output pipe open. On POSIX, each client starts the worker in its own process group. On timeout it stops that group while it still owns the process ID. A helper can survive if it starts a new session or if the client has already collected the wrapper's exit status. On Windows the client can stop only its direct child. Close inherited pipes in helpers that need to run independently.

## Handle a rejected page

A batch can contain a bad input between two valid pages. Read the error on that page and continue processing the other results. For a single-page call, use the structured reason to distinguish an input problem from a failed worker.

| Client  | Check the rejection reason                         | No page reason |
| ------- | -------------------------------------------------- | -------------- |
| Python  | `error.page_error` on `SpiderError`                | `None`         |
| Node.js | `error.pageError` on `SpiderError`                 | `undefined`    |
| Rust    | `blood_spider::page_error(&error)` on an I/O error | `None`         |

Link resolution requires an absolute base URL. This Python example unpacks an archived page, handles `invalid_url` and lets other failures reach the caller.

```python
from blood_spider import Spider, SpiderError

try:
    page = {"html": '<a href="today">Today</a>', "url": "/news/"}
    links = Spider().archive_links([page])[0].unwrap()
except SpiderError as error:
    if error.page_error != "invalid_url":
        raise
    print("Provide a full base URL, such as https://example.org/news/")
```

In Rust, a rejected page from `extract` still returns `Extraction::Error`. Keep the error separate from rows with a field marked `drift`. Those rows can still contain useful values in other fields.

## Stream live pages

Start with a trusted URL on a site you have permission to crawl. Use `follow` to choose which links to visit. For example, `a.product` follows product links from a catalog. The first page has depth 0 and counts toward `limit`. Each result contains the final URL, HTTP status, depth and HTML.

| Client                                                        | Start a crawl                                                   | Stop early                                              |
| ------------------------------------------------------------- | --------------------------------------------------------------- | ------------------------------------------------------- |
| [Python](../bindings/python/README.md#stream-live-pages)      | `with spider.crawl_pages(url, follow="a.product") as pages:`    | Leave the `with` block.                                 |
| [Node.js](../bindings/javascript/README.md#stream-live-pages) | `const pages = spider.crawlPages(url, { follow: "a.product" })` | Break out of `for await` or call `await pages.close()`. |
| [Rust](../bindings/rust/README.md#stream-live-pages)          | `spider.crawl_pages(url, CrawlOptions::default())?`             | Call `close()` or drop the stream.                      |

### Stream articles and collections

Use the [article reader](articles.md) for story text and publisher metadata or the [collection reader](collections.md) for directories and schedules where short links matter. Each call starts a separate crawl. Spider extracts the text before sending records to your application.

| Client example                                               | Read stories                           | Read listings with likely controls removed               |
| ------------------------------------------------------------ | -------------------------------------- | -------------------------------------------------------- |
| [Python](../bindings/python/examples/crawl_readers.py)       | `spider.crawl_articles(url)`           | `spider.crawl_collections(url, filter_controls=True)`    |
| [Node.js](../bindings/javascript/examples/crawl_readers.mjs) | `spider.crawlArticles(url)`            | `spider.crawlCollections(url, { filterControls: true })` |
| [Rust](../bindings/rust/examples/crawl_readers.rs)           | `spider.crawl_articles(url, options)?` | `spider.crawl_collections(url, options, true)?`          |

In Rust, start with `CrawlOptions::default()` for `options`. To turn off the extra menu and filter detection, pass `false` as the last argument in Rust or omit the filter option in Python and Node.js. Filtering affects the extracted text only. Use `follow` to select links.

Read `article.text` from each `CrawlArticle` or `collection.text` from each `CrawlCollection`. Store `source` as the URL Spider fetched. It's the final same-origin URL after redirects. Keep `article.canonical` separately as the publisher's preferred URL. It can be empty, relative or on another site.

Spider follows links even when it omits a page with no matching text. A navigation index still counts toward `limit`, and the first record can come from a linked story. The timeout for each `next()` includes the wait across skipped pages.

The examples in the table follow `a.entry` links one level deep and print one JSON object per result. They use four jobs and a [rolling window](rolling.md#read-https-pages-as-they-arrive) of four, with no delay or retries. Use these settings only where the site permits them. In Rust, pass a `CrawlSchedule` to `crawl_articles_with_schedule` or `crawl_collections_with_schedule`.

Each example takes `articles` or `collections`, followed by an HTTPS URL and the path to your trusted [HTTPS helper](https.md). For Node.js, copy `crawl_readers.mjs` into a project with `blood-spider` installed. Replace the URL and helper path in this command.

```sh
node crawl_readers.mjs articles https://example.org/news/ /usr/local/bin/spider-pool
```

### Set a request deadline

A crawl can visit several pages before it finds the first article. Set the request deadline separately from the time your program will wait for the next result. These examples give each native request five seconds.

| Client  | Read articles                                                                        |
| ------- | ------------------------------------------------------------------------------------ |
| Python  | `spider.crawl_articles(url, request_timeout_ms=5000)`                                |
| Node.js | `spider.crawlArticles(url, { requestTimeoutMs: 5000 })`                              |
| Rust    | `spider.with_request_timeout_ms(5000).crawl_articles(url, CrawlOptions::default())?` |

The same setting applies to page and collection streams, including crawls that use the HTTPS helper. Choose an integer from 1 to 120,000 milliseconds. Omit the setting to use the CLI default. Allow time for retries and crawl delays when setting the client's read timeout.

### Finish or cancel a crawl

If a reader finishes without finding any text, Spider exits with code 1. Python raises `SpiderError`, Node.js rejects the read with `SpiderError` and Rust yields an `Err`. Check every Rust result with `?` to propagate the error. The [cancellation steps](#stream-live-pages) apply to all three streams.

Read to the end to check that the crawl succeeded. A later request can fail after several pages arrive. If your application needs a complete catalog, stage the rows until the iterator finishes. Stopping early cancels the CLI and skips the final status check. On Windows, an HTTPS request already running in curl can continue until its deadline.

In Python, another thread can call `stream.close()` while a consumer waits in `next(stream)`. A cancelled read ends the iterator. Keep one consumer per stream. Treat a cancelled crawl as incomplete.

In Node.js, pass an `AbortSignal` to `crawlPages`, `crawlArticles` or `crawlCollections` to stop a pending read. For a stream pipeline, pass the signal from the pipeline itself. For example, if your object-mode `sink` fails, this stops the crawl and lets the pipeline report the original error.

```js
import { pipeline } from "node:stream/promises";

await pipeline(({ signal }) => spider.crawlArticles(url, { signal }), sink);
```

If you iterate directly, a cancelled read ends like `close()`. Call `signal.throwIfAborted()` after the loop before you mark the crawl complete. [See the Node.js client](../bindings/javascript/README.md#stream-live-pages) for the full example.

For HTTPS with the default transport, install curl 8.4 or later. To use an HTTPS window, configure the [connection helper](https.md). To resume an interrupted crawl or apply a schema only to linked items, use the [CLI with a journal](detail.md).

### Schedule concurrent requests

You can change the number of jobs, the delay between requests and the retry count. The clients start with two jobs, a 250 ms delay and two retries. Keep those settings unless the site permits faster requests.

If one slow page holds up a batch, use a [rolling window](rolling.md). Set the delay and retries to zero and choose a window at least as large as the number of jobs. For an HTTPS window, point the client at the matching [`spider-pool` executable](https.md).

See the complete examples in [Python](../bindings/python/README.md#schedule-concurrent-requests), [Node.js](../bindings/javascript/README.md#schedule-concurrent-requests) or [Rust](../bindings/rust/README.md#schedule-live-requests).

## Keep exact decimal prices

The prices `123456789012345.68` and `123456789012345.69` can round to the same floating-point value. When a cent changes your decision, keep the native JSON replies until you can read them with a decimal parser.

| Client                                      | Extract with a schema                                | Read JSON-LD                         |
| ------------------------------------------- | ---------------------------------------------------- | ------------------------------------ |
| [Python](../bindings/python/README.md)      | `spider.extract_lines(pages, schema=path)`           | `spider.jsonld_lines(pages)`         |
| [Node.js](../bindings/javascript/README.md) | `await spider.extractLines(pages, { schema: path })` | `await spider.jsonldLines(pages)`    |
| [Rust](../bindings/rust/README.md)          | `spider.extract_lines(&pages, rule)?`                | `spider.jsonld_lines(&pages, None)?` |

Each method returns one validated JSON string per input page in order, without the trailing line feed. On a persistent worker, choose the schema or filter when opening the session and pass only the pages to the corresponding method. Check `ok` on every reply. Review the field statuses or script issues before using a partial result.

For Python, use `json.loads(line, parse_float=Decimal)` with `Decimal` from the `decimal` module. In JavaScript, keep the original string if your next step would use `JSON.parse`. Once a parser rounds a number, serializing the result cannot restore the original digits.

## Check typed rows against a saved page

The clients share the [batch extraction protocol](pages/api.md#check-multiple-fields-on-each-page). Record the trusted page once. From the repository root, run the following command with a new output path.

```sh
"$SPIDER_BIN" record examples/original.html --schema examples/product.json \
  --output product-snapshot.json
```

**Python** keeps each page’s position in the result. Handle page errors before reading the rows.

```python
from pathlib import Path
from blood_spider import Spider

pages = [Path(f"examples/{name}.html").read_text(encoding="utf-8") for name in ("moved", "changed")]
for page in Spider().extract_many(pages, baseline="product-snapshot.json", recover_at=75):
    if page.error:
        print(page.error)
        continue
    for row in page.unwrap():
        print(row.key, row.data["price"], row.status["price"])
```

**Node.js** returns a promise. The JavaScript client rejects unsafe integer results. Keep large identifiers in text fields.

```js
import { readFile } from "node:fs/promises";
import { Spider } from "./bindings/javascript/index.js";

const pages = await Promise.all(
  ["moved", "changed"].map((name) => readFile(`examples/${name}.html`, "utf8"))
);
const results = await new Spider().extractMany(pages, {
  baseline: "product-snapshot.json",
  recoverAt: 75,
});
for (const page of results) {
  if (page.error) console.warn(page.error);
  for (const row of page.value ?? []) {
    console.log(row.key, row.data.price, row.status.price);
  }
}
```

**Rust** distinguishes records that need review from page errors. Run the compiled example with the repository root as the working directory.

```rust
use blood_spider::{Extraction, Rule, Spider};

fn main() -> std::io::Result<()> {
    let moved = std::fs::read_to_string("examples/moved.html")?;
    let changed = std::fs::read_to_string("examples/changed.html")?;
    let rule = Rule::Recover("product-snapshot.json", 75);
    for page in Spider::default().extract_many(&[&moved, &changed], rule)? {
        match page {
            Extraction::Ok(rows) | Extraction::Review(rows) => {
                for row in rows {
                    println!("{} {} {:?}", row.key, row.data["price"], row.status["price"]);
                }
            }
            Extraction::Error(error) => eprintln!("{error:?}"),
        }
    }
    Ok(())
}
```

All three examples recover the moved price of 29 and withhold the conflicting price on the second page. For strict checks, omit the recovery threshold or use `Rule::Baseline`. If you have only a schema, use `schema="examples/product.json"` in Python, `{ schema: "examples/product.json" }` in JavaScript or `Rule::Schema("examples/product.json")` in Rust.

### Reuse a worker across batches

If you receive pages in bursts, open an extraction session. The worker loads one schema, baseline or memory file and keeps it in memory between calls. The examples below use the same `pages`, `moved` and `changed` values as above. Each sends two separate requests.

All three clients reject a `recovered` field when you opened a strict session. If the protocol fails, discard the session and inspect the error before starting another one. A page whose fields fail validation can still have a well-formed reply. Use the page status to route it for review.

**Python** closes the worker when you leave the `with` block. If your application calls `fork()`, create a separate session in the child. The parent keeps its own session and can close it while the child is still running.

```python
with Spider().extract_session(baseline="product-snapshot.json", recover_at=75) as session:
    for html in pages:
        for row in session.extract(html):
            print(row.key, row.data["price"], row.status["price"])
```

**Node.js** keeps the worker running until you close the session. Wait for shutdown in `finally` so it also runs if a request throws.

```js
const session = new Spider().extractSession({
  baseline: "product-snapshot.json",
  recoverAt: 75,
});
try {
  for (const html of pages) {
    for (const row of await session.extract(html)) {
      console.log(row.key, row.data.price, row.status.price);
    }
  }
} finally {
  await session.close();
}
```

**Rust** uses a mutable session. Call `close` to check the final exit status. Dropping the session releases the worker but cannot return a shutdown error.

```rust
let mut session = Spider::default()
    .extract_session(Rule::Recover("product-snapshot.json", 75))?;
for html in [&moved, &changed] {
    match session.extract(html)? {
        Extraction::Ok(rows) | Extraction::Review(rows) => {
            for row in rows {
                println!("{} {} {:?}", row.key, row.data["price"], row.status["price"]);
            }
        }
        Extraction::Error(error) => eprintln!("{error:?}"),
    }
}
session.close()?;
```

Use `extract_many` or `extractMany` to keep a result for each page, including errors. Finish one request before starting another. Each request has the same input, output and timeout limits as a single batch. A page error or a row that needs review leaves the session usable.

When a saved page contains many keys, a session builds its lookup table once. In strict mode, a new page can contain just a few of those keys. Recovery requires the same set of keys, in any order. [Compare small pages and large baselines](../benchmarks/indexing/).

Keep the rule file stable while the worker starts. The first request or shutdown can report a startup error. Open a new session to change the rule or threshold. A timeout, an invalid reply or a worker failure ends the session. Spider never resends a request automatically. Always check shutdown for an exit status that disagrees with earlier replies.

[Compare repeated calls and sessions on 32 saved pages](../benchmarks/sessions/).

### Use several approved layouts

When the site serves several versions of the same page, [review and combine the recordings](memory.md). Replace the baseline argument with `memory="layouts.json"` in Python, `{ memory: "layouts.json" }` in JavaScript or `Rule::Memory("layouts.json")` in Rust. For automatic recovery, add `recover_at=88` or `recoverAt: 88`, or use `Rule::RecoverMemory("layouts.json", 88)`. Choose a single source for the entire batch.

## Install a release asset

The original 0.70.0 client archives below need a separate CLI. For a bundled CLI, [use the newer packages](#install-the-cli-and-client-together) on the same release. Download the asset for your client and `SHA256SUMS.txt` from the same release. This example uses GitHub CLI and the Python wheel. For another client, set `asset` to its filename from the table.

```sh
asset=blood_spider-0.70.0-py3-none-any.whl
gh release download v0.70.0 --repo mstuart/blood-spider \
  --pattern "$asset" --pattern SHA256SUMS.txt
grep -F "  $asset" SHA256SUMS.txt | shasum -a 256 -c -
```

Check that the file reports `OK` before installing it. The checksum verifies the file against the publisher's manifest. Only install releases you trust.

| Client  | Asset                                  | Install from the download directory                                                                            |
| ------- | -------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Python  | `blood_spider-0.70.0-py3-none-any.whl` | In an active virtual environment, run `python -m pip install "./$asset"`.                                      |
| Node.js | `blood-spider-0.70.0.tgz`              | In your project, run `npm install "./$asset"` and import from `"blood-spider"`.                                |
| Rust    | `blood-spider-0.70.0.crate`            | Run `tar -xzf "$asset"` and point your Cargo path dependency at the extracted `blood-spider-0.70.0` directory. |
| VS Code | `blood-spider-0.70.0.vsix`             | Run `code --install-extension "./$asset"` or select **Install from VSIX**.                                     |

The following sections also show how to install each client directly from a source checkout.

## Python

Use Python 3.10 or newer. Install the [Python package](../bindings/python/README.md) into a virtual environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install ./bindings/python
```

Run this in the environment. The first page returns `Field Notes` and the second has no heading.

```python
from pathlib import Path
from blood_spider import Spider

spider = Spider(timeout=30)
html = Path("examples/original.html").read_text(encoding="utf-8")
for page in spider.css_many([html, "<p>Other</p>"], "h1"):
    print(page.unwrap())  # ['Field Notes'] then []
print(spider.xpath(html, "//article/@data-sku"))  # ['FN-01']
```

A single-page call or `unwrap()` raises `SpiderError` for a rejected page. To handle failures individually, check `page.error` before reading `page.value`.

## Node.js

Use Node.js 20 or newer. The [JavaScript package](../bindings/javascript/README.md) uses ES modules and includes TypeScript declarations. Import from the checkout in a local `.mjs` file or install the package in your own project with `npm install /absolute/path/to/blood-spider/bindings/javascript` and import from `"blood-spider"`.

```js
import { readFile } from "node:fs/promises";
import { Spider } from "./bindings/javascript/index.js";

const spider = new Spider({ timeoutMs: 30000 });
const html = await readFile("examples/article.html", "utf8");
const story = await spider.article(html);
console.log(story.author); // Ada Lane

const pages = await spider.markdownMany(["", "<h1>News</h1>"]);
for (const page of pages) {
  if (page.ok) console.log(page.value);
  else console.warn(page.error ?? "Empty body");
}
```

Each call returns a promise. A rejected single page or failed command rejects the promise with `SpiderError`.

## Rust

Use Rust 1.85 or newer. In your project's `Cargo.toml`, add a path dependency on the [Rust crate](../bindings/rust/README.md). Supply the path to your checkout.

```toml
[dependencies]
blood-spider = { path = "/absolute/path/to/blood-spider/bindings/rust" }
```

This example resolves a link without fetching it. The second page has no links.

```rust
use blood_spider::{Page, Spider};

fn main() -> std::io::Result<()> {
    let spider = Spider::default();
    let pages = ["<a href='faq'>Help</a>", "<p>Other</p>"];
    let rows = spider.links_many(&pages, "https://example.org/docs/")?;
    assert_eq!(rows[0], Page::Ok(vec!["https://example.org/docs/faq".into()]));
    assert_eq!(rows[1], Page::Ok(vec![]));
    Ok(())
}
```

Configure a path with `Spider::new(path)`. Set `spider.timeout` to a positive `std::time::Duration`. Methods return `std::io::Result`. Match `Page::Ok(value)`, `Page::Empty(value)` or `Page::Error(reason)` to handle each record separately.

## Choose an operation

| Single page               | Python and Rust batch | Node.js batch    | Value                                                                |
| ------------------------- | --------------------- | ---------------- | -------------------------------------------------------------------- |
| `extract(html, rule)`     | `extract_many`        | `extractMany`    | Keyed rows, typed fields and review status                           |
| `css(html, selector)`     | `css_many`            | `cssMany`        | Matching strings in document order                                   |
| `xpath(html, expression)` | `xpath_many`          | `xpathMany`      | Strings from Spider's batch XPath subset                             |
| `links(html, base_url)`   | `links_many`          | `linksMany`      | Distinct same-origin URLs resolved against one base                  |
| `collection(html)`        | `collection_many`     | `collectionMany` | [Directory text, block count and region](collections.md)             |
| `jsonld(html, ...)`       | `jsonld_many`         | `jsonldMany`     | [Matching objects, script numbers, pointers and issues](jsonld.md)   |
| `article(html)`           | `article_many`        | `articleMany`    | Title, author, publication date, canonical URL, text and block count |
| `prose(html)`             | `prose_many`          | `proseMany`      | Story body as plain text or Markdown                                 |
| `markdown(html)`          | `markdown_many`       | `markdownMany`   | Markdown string                                                      |

To [omit likely navigation and filters](collections.md#omit-menus-and-filters), pass `filter_controls=True` in Python or `{ filterControls: true }` in JavaScript and TypeScript. Rust provides `collection_filtered` and `collection_filtered_many`. The default HTML limit is 2 MiB per page.

For a batch, replace the first argument with a collection of HTML strings. The one-shot methods run one process per call. A batch reuses a selector across all pages and returns one result per page in input order.

- A selector with no matches succeeds with an empty list. Duplicate matches are preserved.
- A page without article text, collection text or Markdown returns the empty payload. In a batch, check for `ok == false` without a page error or `Page::Empty` in Rust.
- A record that exceeds a native limit can return `limit`. Other records keep their positions. An invalid selector, failed command, timeout or malformed reply fails the whole call.

The clients buffer each batch. Keep HTML within 2 MiB per page unless you enable [larger saved pages](#read-larger-saved-pages). The clients reject an encoded line over 4 MiB or a batch over 1,000 pages or 16 MiB on the wire. The default timeout is 30 seconds per call. For very large output, split the input further. All three clients cap stdout at 64 MiB per call. For a larger archive, send several batches through an [archive session](#reuse-a-link-resolver) or use the [CLI protocol](pages/api.md#collect-links-from-saved-pages) directly.

### Resolve links from different page URLs

Use `archive_links` in Python or Rust and `archiveLinks` in Node.js when each page has its own URL. Pass the original URL together with the saved HTML. Spider resolves relative links and checks the origin separately for each page in one offline process.

```python
from blood_spider import Spider

html = '<a href="next">Next</a>'
pages = [
    {"url": "https://example.org/docs/", "html": html},
    {"url": "https://example.net/news/", "html": html},
]
for result in Spider().archive_links(pages):
    print(result.error or result.value)
```

The first result contains `https://example.org/docs/next`. The second contains `https://example.net/news/next`. In Node.js, pass the same objects to `await spider.archiveLinks(pages)`. In Rust, import `blood_spider::ArchivePage` and call `spider.archive_links(&[ArchivePage { url, html }])?`.

Each input must have exactly two strings, `url` and `html`. Both count toward the encoded line limit. An unusable URL produces `invalid_url` at that page's position. Later pages still use their own URLs. A page with no eligible links returns an empty list.

### Read JSON-LD from several saved pages

When product data lives in script elements, call `jsonld` with one HTML string or use a batch method below. Each method starts one offline CLI process for the batch. A page with one broken script can still supply a valid offer from another script. [Review the report](jsonld.md#read-several-saved-pages) before importing any values.

| Client                                                            | Read only offers                                    | How to check the result                                     |
| ----------------------------------------------------------------- | --------------------------------------------------- | ----------------------------------------------------------- |
| [Python](../bindings/python/README.md#read-embedded-json-ld)      | `spider.jsonld_many(pages, type_name="Offer")`      | Read `ok` before using the report. Fractions use `Decimal`. |
| [Node.js](../bindings/javascript/README.md#read-embedded-json-ld) | `await spider.jsonldMany(pages, { type: "Offer" })` | Check `ok` and `error`. Unsafe integers reject the batch.   |
| [Rust](../bindings/rust/README.md#read-embedded-json-ld)          | `spider.jsonld_many(&pages, Some("Offer"))?`        | Handle `Ok`, `Review` and `Error` separately.               |

To preserve decimal places and large identifiers, use `jsonldLines` in Node.js or `jsonld_lines` in Rust. Each string contains a complete reply without its line ending. The clients validate the reply and keep the original number tokens. Parse the string with a decimal-aware reader before doing arithmetic. The default numeric conversions can round values.

### Reuse a JSON-LD worker

Open a session when saved articles arrive over time. Each session runs one offline `spider batch jsonld` process. Choose the type when you open it. Omit the filter (pass `None` in Rust) for root objects and graph members.

| Client                                                             | Open                                             | Read a batch                      | Finish                               |
| ------------------------------------------------------------------ | ------------------------------------------------ | --------------------------------- | ------------------------------------ |
| [Python](../bindings/python/README.md#reuse-a-json-ld-worker)      | `spider.jsonld_session(type_name="NewsArticle")` | `session.jsonld_many(pages)`      | Use `with` or `session.close()`      |
| [Node.js](../bindings/javascript/README.md#reuse-a-json-ld-worker) | `spider.jsonldSession({ type: "NewsArticle" })`  | `await session.jsonldMany(pages)` | `await session.close()` in `finally` |
| [Rust](../bindings/rust/README.md#reuse-a-json-ld-worker)          | `spider.jsonld_session(Some("NewsArticle"))?`    | `session.jsonld_many(&pages)?`    | `session.close()?`                   |

Send one batch at a time. The batch limits and timeout apply to each call. Use `session.jsonld(html)` for one page and inspect the report's `issues` and `items`. A partial report, an empty report, or a rejected page leaves the worker available. A timeout, malformed reply, or process failure ends the session. Closing the session checks the exit status against all replies, including earlier batches.

### Reuse a link resolver

Open an archive session when saved pages arrive in batches. Each session runs one offline `spider batch links` process. Supply a URL for every page, even when consecutive pages come from the same site. The following example uses `html` and `pages` from [the link example](#resolve-links-from-different-page-urls).

```python
with Spider().archive_session() as session:
    print(session.links(html, "https://example.org/shop/"))
    for result in session.archive_links(pages):
        print(result.error or result.value)
```

The first call returns `["https://example.org/shop/next"]`. The second still resolves the links under `/docs/` and `/news/`. A rejected URL in a batch leaves the worker available for later calls. A single-page `links` call reports rejection as an exception or a Rust I/O error.

| Client                                                            | Open                        | Resolve a batch                     | Finish                               |
| ----------------------------------------------------------------- | --------------------------- | ----------------------------------- | ------------------------------------ |
| [Python](../bindings/python/README.md#reuse-a-link-resolver)      | `spider.archive_session()`  | `session.archive_links(pages)`      | Use `with` or `session.close()`      |
| [Node.js](../bindings/javascript/README.md#reuse-a-link-resolver) | `spider.archiveSession()`   | `await session.archiveLinks(pages)` | `await session.close()` in `finally` |
| [Rust](../bindings/rust/README.md#reuse-a-link-resolver)          | `spider.archive_session()?` | `session.archive_links(&pages)?`    | `session.close()?`                   |

Finish each call before starting the next. The batch limits and timeout apply to each call separately. Closing the session checks the worker's exit status against all replies. A timeout, malformed reply, or worker failure ends the session.

### Read larger saved pages

For article, collection, Markdown and prose calls in Spider 0.39 or later, opt into larger HTML inputs when you expect a page over 2 MiB. Check the encoded line size first. The quotes, HTML and JSON escapes must fit in 4 MiB in total. Use the [file command](query.md#read-the-body-of-a-story) if a regular file fits before escaping but the frame would be too large.

For a batch of news stories, these examples return the body of each story as Markdown. They assume `client` is a Spider client and `pages` contains saved HTML strings.

| Client  | Read one batch                                                     | Open a worker for repeated batches                       |
| ------- | ------------------------------------------------------------------ | -------------------------------------------------------- |
| Python  | `client.prose_many(pages, markdown=True, large_file=True)`         | `client.prose_session(markdown=True, large_file=True)`   |
| Node.js | `await client.proseMany(pages, {markdown: true, largeFile: true})` | `client.proseSession({markdown: true, largeFile: true})` |
| Rust    | `client.large_file().prose_markdown_many(&pages)?`                 | `client.large_file().prose_markdown_session()?`          |

Read the [Python](../bindings/python/README.md), [Node.js](../bindings/javascript/README.md) and [Rust](../bindings/rust/README.md) examples for handling empty bodies and closing sessions. A rejected page can have an error even when the next page succeeds.

### Reuse an article worker in Python

If you have all the HTML, call `Spider().article_many(pages)` once. When files arrive in groups, open an article session to keep one process running. Use the Python package and CLI from the same checkout.

Run this example from the repository root. It reads a streamed story, an empty page and a second story without fetching a URL.

```python
from pathlib import Path
from blood_spider import Spider

def saved(name):
    return Path("examples", name + ".html").read_text(encoding="utf-8")

with Spider().article_session(resolve_streams=True) as reader:
    for page in reader.article_many([saved("marsh-update"), ""]):
        if page.error:
            print("Rejected", page.error)
        elif page.ok:
            story = page.unwrap()
            print(story.author, story.blocks)
        else:
            print("No story")
    print(reader.article(saved("friday-ferry")).title)
```

Expected output

```text
Rowan Reed 4
No story
Friday ferry moves to South Pier
```

Set `resolve_streams=True` to [retry an empty body from saved fragments](articles.md#recover-a-story-split-across-saved-html). You can also pass it to `Spider().article(html)` or `Spider().article_many(pages)`. The default is off. Choose `large_file=True` when you open the session for [larger saved pages](#read-larger-saved-pages).

A page with no body can still have a title or byline. A rejected page has an error and no article. Finish one call before starting the next. The `with` block closes the worker and checks its exit status.

### Reuse a Markdown worker

When pages arrive over time, open a session and send one page or a batch at a time. Select the mode when you open the session. Use a separate session for full-page Markdown.

| Client                                                              | Keep main content                        | Send several pages                  | Finish                               |
| ------------------------------------------------------------------- | ---------------------------------------- | ----------------------------------- | ------------------------------------ |
| [Python](../bindings/python/README.md#reuse-a-markdown-worker)      | `spider.markdown_session(main=True)`     | `session.markdown_many(pages)`      | Use `with` or `session.close()`      |
| [Node.js](../bindings/javascript/README.md#reuse-a-markdown-worker) | `spider.markdownSession({ main: true })` | `await session.markdownMany(pages)` | `await session.close()` in `finally` |
| [Rust](../bindings/rust/README.md#reuse-a-markdown-worker)          | `spider.markdown_main_session()?`        | `session.markdown_many(&pages)?`    | `session.close()?`                   |

Use `session.markdown(html)` for a single page. Wait for each call to finish before sending another. A batch preserves order and distinguishes empty output from a rejected input. Check failures before storing results. Closing the session checks the final worker status.

### Read a mixed layout

Try the [harbor guide](../examples/harbor-guide.html) with both Markdown readers. The experimental `--focus` reader keeps the ferry directions and boarding table. The broader `--main` reader also includes links under “More trips.”

Use the single-page call for one HTML string or open a session to reuse the worker. Each client link opens a runnable example that reads the guide and then an empty page.

| Client                                                          | Read one page                                  | Reuse a worker                            |
| --------------------------------------------------------------- | ---------------------------------------------- | ----------------------------------------- |
| [Python](../bindings/python/README.md#read-a-mixed-layout)      | `spider.markdown(html, focus=True)`            | `spider.markdown_session(focus=True)`     |
| [Node.js](../bindings/javascript/README.md#read-a-mixed-layout) | `await spider.markdown(html, { focus: true })` | `spider.markdownSession({ focus: true })` |
| [Rust](../bindings/rust/README.md#read-a-mixed-layout)          | `spider.markdown_focus(&html)?`                | `spider.markdown_focus_session()?`        |

Choose one mode per session. Combining `main` and `focus` raises `ValueError` in Python and `RangeError` in Node.js. Rust uses separate methods. [Compare the output](../examples/README.md#compare-readers-on-the-same-page) before indexing a collection. The model can omit short labels or words inside links.

### Keep just the main content or repair saved HTML

If `html` contains `<nav>Menu</nav><main><h1>Routes</h1></main>`, the main content reader returns `# Routes` followed by a newline. The ordinary Markdown call keeps the menu too.

| Client  | Main content as Markdown                      | Separate list entries with missing end tags          |
| ------- | --------------------------------------------- | ---------------------------------------------------- |
| Python  | `client.markdown(html, main=True)`            | `client.css(html, "li", repair_html=True)`           |
| Node.js | `await client.markdown(html, { main: true })` | `await client.css(html, "li", { repairHtml: true })` |
| Rust    | `client.markdown_main(html)?`                 | `client.css_repaired(html, "li")?`                   |

For the list example, use `<ul><li>Oak<li>Pine</ul>`. Each client returns `["Oak", "Pine"]`. Without [HTML repair](query.md#repair-common-html-omissions-in-saved-pages), the first entry includes the text of the second one. XPath accepts the same option in Python and Node.js. Rust provides `xpath_repaired`.

For batches in Python and Node.js, pass the same options after the pages and selector. In Rust, use `markdown_main_many`, `css_repaired_many` or `xpath_repaired_many`. Each page retains its input position. The options apply to the entire batch.

## VS Code

With VS Code 1.90 or newer and Python 3.10 or newer, package and install the [VS Code extension](../editors/vscode/README.md) from the checkout.

```sh
python3 editors/vscode/package.py
code --install-extension editors/vscode/blood-spider-0.70.0.vsix
```

In a trusted workspace, set **Blood Spider › Executable** in user settings to the absolute CLI path if `spider` is outside PATH. The extension uses this setting independently of the clients.

1. Open `examples/changed.html` in HTML language mode. Run **Blood Spider: Inspect with Schema or Baseline** and select **Baseline**. Choose `examples/regression.json`.
2. Select the price field and compare **Primary** with **Witness**. The old price is 49.00 and the current price is 29.00. Choose **Open matches** to open the preview as untitled JSON.
3. Return to the HTML editor, run **Blood Spider: Check CSS or XPath with Spider**, choose **CSS** and enter `[itemprop=price]`. The native result is `["29.00"]`.

To explore a page without a schema, use **Blood Spider: Inspect HTML**. The [inspector](inspect.md) works on a temporary copy of the current editor buffer, including unsaved edits. Run it again to refresh the snapshot. Interactive previews use browser selectors, which can differ from the CLI. Keep reports and extracted values private when the source contains sensitive data.

## Run the integration tests

On Linux with the three language toolchains available, run `python3 scripts/bindings.py ./spider`. Cargo fetches its locked dependencies on the first run. To exercise the interactive webview too, install the docs dependencies with `npm ci --prefix docs --ignore-scripts` and set `CHROMIUM_PATH` to the Chrome or Chromium executable before testing. The tests use local fixtures, a simulated VS Code host and the built Spider CLI.

To build the four release assets locally, put all four native archives in `dist/` and run `python3.12 scripts/package_clients.py dist` from the repository root. The script needs Python with `venv` and pip, npm and Cargo. It installs a pinned wheel builder in a temporary environment, builds the crate with its lockfile and checks the packaged source files before copying the four archives into `dist/`. The GitHub bundle job also tests the clients against the Linux release executable and adds all four archives to `SHA256SUMS.txt`.
