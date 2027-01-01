# Blood Spider

[![Blood checks](https://github.com/mstuart/blood-spider/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/mstuart/blood-spider/actions/workflows/check.yml)

Read articles, extract product offers and catch selectors that silently pick the wrong value. Use Spider as a native Blood library, an interactive CLI or an MCP server. Start with saved pages, then run resumable crawls or capture a JavaScript application with Chromium.

[Get started](docs/pages/start.md) · [Guide](docs/pages/guide.md) · [Reference](docs/pages/api.md) · [Examples](examples/) · [Benchmarks](benchmarks/) · [Recent changes](#recent-changes) · [Agent skill](agent-skill/SKILL.md)

## Choose a workflow

| You need to | Start here |
| --- | --- |
| Keep short links on a directory or schedule | [Read the collection](docs/collections.md) or replay a journal with `--collections`. |
| Keep just the paragraphs, quotations and lists in a story | [Read prose](docs/query.md#read-the-body-of-a-story) as plain text or Markdown. |
| Read an article or collect products | [Try the readers](#choose-a-reader) on saved HTML. |
| Extract one row per linked item | [Follow listing and detail pages](docs/detail.md) in the same crawl. |
| Crawl a site and review its pages offline | [Record a journal](#run-a-crawl-you-can-resume). |
| Share URLs across workers | [Use the native queue](#share-a-queue) and [monitor progress](docs/operations.md). |
| Render only when HTTP misses a field | [Set a minimum match count](docs/browser.md#choose-http-or-chromium) and give Chromium a fallback action. |
| Query XML or read PDF and Office files | [Use the Python readers](docs/documents.md) for XPath 1.0, merged Office cells and opt-in [English OCR](docs/documents.md#read-scanned-pdf-pages). |
| Call Spider from another language | [Try Python, Node.js, Rust or the VS Code inspector](docs/integrations.md). |

## Choose a reader

Run these examples from a source checkout after [building the CLI](#build-and-run). These commands read local files.

```sh
./spider discover examples/discover.html
./spider article examples/article.html --text
./spider prose examples/prose.html --markdown --include-title
./spider collection examples/collection.html --text
./spider jsonld examples/jsonld.html --type Offer
```

[Discovery](docs/discover.md) finds Field Notes at 29.00 USD and Pocket Map at $12.50. The second item has no currency code. Inspect the price evidence to see which element supplied each value. To collect one report per page on a site you can crawl, run `spider crawl URL --discover --paginate --stream`.

The [article reader](docs/articles.md) returns two paragraphs about a ferry crossing. Omit `--text` for the title, author, date and canonical URL. Use `crawl URL --articles --stream` for one JSON record per story.

Use [`prose --include-title`](docs/query.md#include-the-story-heading) to keep the story heading. In the example, the first line is `# Crossing times`. Omit the flag for just the body.

For documentation, code and tables, try `./spider markdown examples/article.html --main`. The [first comparisons](#first-comparisons-on-unfamiliar-sites) show why it helps to test each reader on pages like yours.

The [collection reader](docs/collections.md) keeps both ferry departures, including the linked names. It skips the hidden departure and the site menu. On [90 listings and collections](benchmarks/collections/), it recovered 89% of reference words on average. Trafilatura recovered 64% and had higher precision.

The [JSON-LD reader](docs/jsonld.md) finds a USD 29.00 offer at `/@graph/1/offers` in script 1. Keep the pointer and inspect `issues` before trusting a price. If a site omits structured data or you need to detect a redesign, use a field schema.

If the page needs JavaScript, [wait for a stable list and collect rows](docs/browser.md) while a button or scroll action reveals more. The [example plan](examples/browser-collection.json) runs against a local fixture.

## Read a list or a batch

To get just the matching strings, add `--values`. This example returns `["Field Notes"]`.

```sh
./spider extract examples/original.html --css h1 --values
```

Process many saved pages with [`batch article`, `batch collection`, `batch jsonld`, `batch prose` or `batch markdown`](docs/pages/api.md#process-saved-pages-in-a-batch). Each line carries a JSON string containing HTML. Spider writes one result per line. The Markdown reader keeps rectangular tables, including empty cells and literal pipes.

For multilingual sites, [import language alternatives](examples/import/) from a sitemap. To follow product cards whose destination lives in `data-url`, choose a [link attribute](docs/filters.md#follow-a-custom-attribute).

To [reuse a selector across pages](docs/pages/api.md#reuse-one-selector-across-a-batch), send one JSON string per line. The second page has no title, so its values list is empty.

```sh
printf '%s\n' '"<h2>Field Notes</h2>"' '"<p>Other</p>"' | ./spider batch css h2
# {"ok":true,"values":["Field Notes"]}
# {"ok":true,"values":[]}
```

Use `batch xpath '//a/@href'` for raw attributes. To [resolve links offline](docs/pages/api.md#collect-links-from-saved-pages), pipe `{"url":"https://example.org/shop/","html":"<a href=sale>Sale</a>"}` into `spider batch links`. The result contains `https://example.org/shop/sale`. Spider makes no requests.

See [the five fixes and their measurements](benchmarks/iterations/) for comparisons with Scrapy, Scrapling, lxml, Trafilatura, feedparser and markdownify. The [0.10 benchmarks](benchmarks/competition/) cover earlier versions.

## Run a crawl you can resume

Use a private journal to stream results without keeping the whole site in memory. Replace the example URL with a catalog you can crawl.

```sh
spider crawl https://example.org/shop --paginate --discover --depth 10 \
  --stream --journal shop-run --keep-going --stats visits.json > products.jsonl
```

For a wider crawl, [filter links](docs/filters.md) with `--allow-path /shop/ --deny-path /shop/cart --drop-query utm_source`. Use only keys you know the site ignores when selecting content.

When you upgrade from 0.34 or earlier, [back up the full journal](docs/journal.md#resume-a-journal-from-an-earlier-version) first. A new commit upgrades the manifest.

If the run stops, repeat the command with `--resume` and write to a **new** output file. Spider replays saved pages before fetching pending ones. Inspect `visits.json` for exhausted requests. Exit `1` can mean partial results. A failed seed or invalid state still exits `2`. See [journals and failure reports](docs/journal.md).

For a native Blood integration, [prepare a contract once](docs/prepared.md) or reuse a parsed document for queries, discovery, article text and Markdown.

## Share a queue

Send one URL per line. The commands below enqueue two spellings of the same page and inspect the queue without making a network request.

```sh
printf '%s\n' https://example.org/ https://example.org/#top | ./spider frontier enqueue pages
./spider frontier status pages
# {"pending":1,"succeeded":0,"failed":0,"leased":0}
```

On a site you can crawl, run `./spider frontier work pages --css h1 --adaptive`. Use `./spider frontier export pages` to stream the results as JSON Lines. Each worker leases one origin at a time. A worker can reclaim unfinished tasks after a crash. Delivery is at least once.

If you submit results from a remote worker, [save the reply before sending it](docs/frontier.md#retry-a-completion-after-a-lost-acknowledgment). Use `frontier complete pages --idempotent` on the first attempt and any retry. The coordinator recognizes the same reply bytes after a lost acknowledgment. Repeating the fetch can still make another network request.

Keep the [queue](docs/frontier.md) on one coordinator. Workers can run on other machines through a trusted channel. The [monitor](docs/operations.md) can adjust concurrency for CPU and memory use, expose Prometheus metrics and export OpenTelemetry data. This queue stores selected values. Choose a journal when you need to keep the HTML.

## Test a scraper without another request

Once you have a [crawl journal](docs/journal.md), you can test a schema and extract new fields while the original site is offline.

```sh
spider audit shop-run --schema examples/product.json --min-coverage 80 &&
  spider export shop-run --schema examples/product.json > prices.jsonl
```

The [audit](docs/audit.md) fails if fewer than 80% of the saved pages have fully verified rows. It also fails on key errors and conflicting fields, even above that threshold. Check `pending` before treating an interrupted crawl as complete. [Offline export](docs/offline.md) streams the saved pages in discovery order.

In a [100-product loopback test](benchmarks/replay/MANIFEST.md), Spider 0.35 took about 271 ms to record a journal. Exporting those pages took 6.4 ms without contacting the site. A fresh crawl took 21.1 ms. Recording adds work up front. Reuse the journal to try different schemas on the same data.

For JavaScript lists, [collect by product ID](docs/browser.md#collect-rows-by-key) to keep different products even when they cost the same. When two seeds return different prices for one SKU, the [pipeline](docs/pipeline.md) keeps that SKU out of the export. Use `python3 -m pipeline conflicts crawl.db` to inspect the competing records.

## Check what changed

Save a page you have permission to read, then repeat the command to check it again. Use a new private directory for the cache and the exported HTML.

```sh
dir=$(mktemp -d)
spider refresh https://example.org/ --cache "$dir/home.json" --output "$dir/home.html"
spider refresh https://example.org/ --cache "$dir/home.json" --output "$dir/home.html"
```

The [refresh report](docs/refresh.md) distinguishes a changed page, an identical HTTP 200 response and an HTTP 304 that reuses your saved copy. Check `markdown_changed` to see whether the Markdown also changed. To read an API or submit a form from Blood, use the [typed HTTP client](docs/requests-api.md).

## When the selector still matches

A store moves the current price into a new element and keeps the old CSS class on the crossed-out price.

```html
<s class="price">49.00</s>
<strong itemprop="price">29.00</strong>
```

The selector `.price` still returns exactly one number. The [product schema](examples/product.json) checks it against `[itemprop=price]` on the same product. When they disagree, Spider sets `data.price` to `null`, keeps both observations in `checks` and exits with code `1`. A downstream importer can reject the row.

## Install Spider

Use the [native releases](https://github.com/mstuart/blood-spider/releases) for Linux x86-64 or ARM64, Apple silicon and Windows x86-64. Check the selected archive against `SHA256SUMS.txt` before extracting it. See the [Homebrew](docs/homebrew.md) and [Docker](docs/docker.md) guides for alternative installations. Browser adapters and examples live in the source tree. To use an installed CLI with the Node adapters, set `SPIDER_BIN` to its absolute path and install the dependencies from the matching source version.

## Build and run

Install [Blood 0.0.27](https://github.com/anomalyco/blood/releases/tag/v0.0.27), Clang 16 or newer and Git. Install curl 8.4 or later for HTTPS, cookie jars and request plans. The optional renderer needs Node.js and Chromium.

```sh
git clone https://github.com/mstuart/blood-spider.git
cd blood-spider
blood pkg fetch
blood build --release --frozen -o spider
./spider test examples/regression.json
```

Expect `{"ok":true,"changes":[]}`. The three layouts below use local HTML. The last two commands intentionally return exit code `1`.

```sh
./spider extract examples/original.html --baseline examples/regression.json
./spider extract examples/moved.html --baseline examples/regression.json
./spider extract examples/changed.html --baseline examples/regression.json
```

| Layout | Price check | Exported price |
| --- | --- | --- |
| [Original](examples/original.html) | Both selectors agree | `29.00` |
| [Moved](examples/moved.html) | `candidate`, with suggested CSS for review | `null` |
| [Conflict](examples/changed.html) | `conflict`, with both observed values | `null` |

## Inspect a conflict

Create a [self-contained report](docs/inspect.md) from a saved page. This example exits with `1` because the price needs review. Open `review.html`, select **Witness** and compare `29.00` with the `49.00` matched by `.price`. Click a node to try a new selector, then validate it with `spider extract`. Reports include the source page and any baseline values. Keep them private.

```sh
./spider inspect examples/changed.html --baseline examples/regression.json --output review.html
```

## Explore a page

Start `./spider shell examples/original.html` and enter one command per line.

```text
css h1::text
xpath //article/@data-sku
{"steps":[{"css":"article"},{"css":"[itemprop=price]"}]}
quit
```

The session returns `Field Notes`, `FN-01` and `29.00`. Each result includes a count and a list of values. See [query plans](docs/query.md) to search by text or regex, walk the DOM, find similar elements or remove navigation before extraction.

## Check a redesign

When a site alternates between layouts, [combine approved snapshots](docs/memory.md). Record each layout separately, replay both, and check each key and price. Run `spider learn first.json second.json --approve --output layouts.json` only after review. Then use `spider extract page.html --memory layouts.json` to inspect suggested repairs.

Use [adaptive matching](docs/adaptive.md) to compare a new page with an approved snapshot. A stable marker like `data-testid` can help Spider recognize a value after a redesign. A label changing from “Price” to “Was” can stop a match even if the selector and witness agree. New recordings use version 2. Spider 0.5 reads version 1 and 2 recordings and rebuilds the evidence from the saved HTML. Older readers may reject the new metadata. Keep the original fixtures during rollout.

## Command overview

| Task | Command |
| --- | --- |
| Read all headings | `./spider extract examples/original.html --css h1` |
| [Recover a moved price](docs/pages/guide.md#accept-a-replacement-automatically) | `./spider extract examples/moved.html --baseline examples/regression.json --recover-at 75` |
| [Count products with XPath 1.0](docs/xpath.md) | `./spider xpath examples/original.html --xpath 'count(//article)'` with Python 3 and lxml |
| Read an attribute with XPath | `./spider extract examples/original.html --xpath '//article/@data-sku'` |
| Export a table | `./spider extract examples/original.html --schema examples/product.json --format csv` |
| Generate a regression fixture | `./spider record examples/original.html --schema examples/product.json --output baseline.json` |
| Try a new selector offline | `./spider replay baseline.json --schema examples/product.json` |
| Compare today's page with a reference | `./spider test baseline.json --against examples/changed.html` |
| Compare two recordings | `./spider diff examples/regression.json baseline.json` |
| Convert HTML to readable Markdown | `./spider markdown examples/original.html` |
| Export XML with field status | `./spider extract examples/original.html --schema examples/product.json --format xml` |
| [Import URLs from a sitemap, feed or CSV](examples/import/) | `./spider seeds examples/import/sitemap.xml --from sitemap` |
| Run the offline MCP server | `./spider mcp` |

Run `./spider --help` for all commands. See the [reference](docs/pages/api.md) for the supported XPath subset, field types, confidence scores and limits.

## Crawl a website

Only crawl sites you have permission to access. The CLI accepts private addresses for local testing. Keep the seed URL and file paths under your control.

```sh
./spider crawl https://example.com --depth 2 --limit 5 --state queue.json --format jsonl --output pages.jsonl
./spider crawl https://example.com --depth 2 --limit 20 --state queue.json --resume --format jsonl --output pages.jsonl
```

Spider checks robots rules, stays on the original origin, and saves each completed batch. The second command returns previously saved pages and any new ones. The default is two concurrent requests. Set `--jobs 1` for sequential requests or `--cookies site.cookies` to persist a session. Keep state files private because they contain page bodies. See [how to resume a crawl](docs/pages/guide.md#crawl-one-origin).

For a large collection, use `--stream` to write JSONL as batches finish. Without `--state`, Spider releases each batch of HTML before fetching the next. Checkpointed runs keep up to 32 MiB to replay saved pages. Set `--follow 'a[rel=next]'` to follow pagination and `--auto-throttle` to adjust the delay based on batch latency. The [guide](docs/pages/guide.md#stream-each-page) explains partial results and checkpoint replay.

On Linux or macOS, the release archive includes a helper for [reusing TLS connections](docs/https.md). Pass a trusted path when crawling an HTTPS site without cookies.

```sh
./spider crawl https://example.com/ --https-pool ./spider-pool --limit 10 --stream
```

### Choose an integration

| Need | How to start |
| --- | --- |
| Read an HTTP API or submit a form | [Request plans](docs/request.md) support methods, query parameters, headers, JSON, forms, multipart file uploads, cookies and response metadata. |
| Interact with forms or wait for JavaScript | [Browser plans](docs/browser.md) run in sandboxed Chromium. Wait for text or an attribute, select an option, press a key and read updated values without saving the page. Try the [local example](examples/browser.json) with a real page, session state and screenshot. |
| Keep a page open across actions | Use an [interactive browser session](docs/browser.md#keep-a-page-open) over JSON Lines or [MCP](docs/webmcp.md#control-a-live-page). |
| Distribute work across processes or hosts | Use the [async pipeline](docs/pipeline.md) with SQLite, leases, retries and configurable middleware. Add `--persistent` to reuse each worker and `pipeline enqueue` to add seeds to a running queue. |
| Schedule more than one starting URL | [Job plans](docs/jobs.md) support named sessions, priority, filters, key deduplication, summary counts and streaming verified records. |
| Collect a public storefront catalog | [The storefront example](examples/storefront/) reads Shopify-compatible collection and product feeds and deduplicates variants. |
| Control the crawl in your application | [Implement the Spider trait](examples/hooks/) to filter, edit or keep pages and stop early. |
| Use a model to inspect pages | [MCP](docs/webmcp.md) accepts supplied HTML offline by default. An explicit origin enables single and batch GET requests. The [optional bridge](docs/webmcp.md#add-a-local-http-transport) adds loopback HTTP, approved browser plans and screenshots. |

## Use the library

The [client manifest](examples/client/package.blood) pins the source revision and shows Blood's capability grants. The [consumer tests](examples/client/client_tests.blood) cover direct extraction, conflicting values and repeated queries on one parsed document.

```blood
namespace examples

test "read a heading" {
    let spec = spider.parse_contract(
        r#"{"fields":[{"name":"title","css":"h1"}]}"#
    )?
    let rows = spider.extract("<h1>Field Notes</h1>", spec, [])?
    assert spider.verified(rows.view_of())
    assert rows[0].fields[0].value == "Field Notes"
}
```

```sh
cd examples/client
blood pkg lock
blood test --engine native --frozen
```

## Recent changes

| Version | What you can do |
| --- | --- |
| [0.58](CHANGELOG.md) | [Detect a currency switch inside a wrapper](benchmarks/offer_wrappers/), [recover a dropped lease renewal](docs/pipeline.md#connect-another-host) and [compare article and main text readers](benchmarks/prose_regions/) |
| [0.57](https://github.com/mstuart/blood-spider/releases/tag/v0.57.0) | [Ignore sample links and separate nested prices](benchmarks/optional_markup/#ignore-sample-links-and-separate-nested-prices), [check crossed-out amounts](docs/memory.md) and [handle middleware failures](docs/pipeline.md) |
| [0.56](https://github.com/mstuart/blood-spider/releases/tag/v0.56.0) | [Recover a product description, an older article or a single forum post](benchmarks/reader_throughput/#which-pages-changed-in-056) and [choose a selector for other layouts](docs/query.md#check-which-paragraphs-spider-kept) |
| [0.55](https://github.com/mstuart/blood-spider/releases/tag/v0.55.0) | [Keep footer totals out of prices](benchmarks/optional_markup/#separate-direct-rows-from-a-footer), [check retry timing](benchmarks/rolling_failures/) and [wait for stable rows](docs/browser.md#collect-a-changing-list) |
| [0.54](https://github.com/mstuart/blood-spider/releases/tag/v0.54.0) | [Keep the story heading and links](benchmarks/block_placement/#what-changes-with-the-headline-included), [read formatted measurements](benchmarks/office_values/#word-table-values) and [check Excel formula results](docs/documents.md#check-cached-formula-results-in-excel) |
| [0.53](https://github.com/mstuart/blood-spider/releases/tag/v0.53.0) | [Copy highlighted source](benchmarks/numbered_code/#what-changes-with-highlighting), [recover long articles](benchmarks/reader_throughput/#which-pages-improved-in-053) and [set a request deadline in each client](docs/integrations.md#set-a-request-deadline). |
| [0.52](https://github.com/mstuart/blood-spider/releases/tag/v0.52.0) | [Detect swapped table values](benchmarks/header_controls/), [keep old prices out of new prices](benchmarks/optional_markup/#separate-prices-after-an-omitted-paragraph-end) and [copy a numbered listing](benchmarks/numbered_code/). |
| [0.51](https://github.com/mstuart/blood-spider/releases/tag/v0.51.0) | [Keep successful rows when a child request fails](docs/rolling.md#continue-after-a-child-request-fails) and [plan for the first retry on an older queue](docs/frontier.md#plan-for-the-first-retry-on-an-older-queue). |
| [0.50](https://github.com/mstuart/blood-spider/releases/tag/v0.50.0) | [Keep row labels and values together in an article](docs/query.md#keep-a-table-in-a-story) and [check table accuracy against Trafilatura](benchmarks/prose_tables/). |
| [0.49](https://github.com/mstuart/blood-spider/releases/tag/v0.49.0) | [Separate dropdown groups](benchmarks/optional_markup/#read-a-dropdown-with-several-groups) and [recover articles beside form controls and embedded posts](benchmarks/reader_throughput/#which-forms-and-blog-posts-did-the-reader-recover). |
| [0.48](https://github.com/mstuart/blood-spider/releases/tag/v0.48.0) | [Keep footer totals out of prices](docs/query.md#repair-common-html-omissions-in-saved-pages) and [recover deeply styled articles](benchmarks/reader_throughput/#did-deeper-pages-need-a-different-fix). |
| [0.47](https://github.com/mstuart/blood-spider/releases/tag/v0.47.0) | [Read a story inside a page-wide form](docs/query.md#read-the-body-of-a-story) and [compare both readers on 388 mixed pages](benchmarks/reader_throughput/#how-often-did-the-form-fallback-help). |
| [0.46](https://github.com/mstuart/blood-spider/releases/tag/v0.46.0) | [Keep linked lists in rendered articles](benchmarks/technical/), [read deeply styled paragraphs](docs/query.md#read-the-body-of-a-story) and [stop repeated redirects](docs/pages/api.md#network-and-crawl-options). |
| [0.45](https://github.com/mstuart/blood-spider/releases/tag/v0.45.0) | [Stop helpers on a batch timeout](docs/integrations.md) and [skip links padded with nonbreaking spaces](benchmarks/daniel/LAYOUTS.md#which-pages-changed-in-045). |
| [0.44](https://github.com/mstuart/blood-spider/releases/tag/v0.44.0) | [Stop a pending Node.js crawl](docs/integrations.md#finish-or-cancel-a-crawl), [wait through iframe reloads](docs/browser.md#authorize-assets-and-frames) and [diagnose large HTTPS windows](docs/rolling.md#read-https-pages-as-they-arrive). |
| [0.43](https://github.com/mstuart/blood-spider/releases/tag/v0.43.0) | [Stream articles from Python, Node.js or Rust](docs/integrations.md#stream-articles-and-collections), [follow a moved column](docs/memory.md#recover-a-moved-column) and [wait on the active iframe](docs/browser.md#authorize-assets-and-frames). |
| [0.42](https://github.com/mstuart/blood-spider/releases/tag/v0.42.0) | [Resume a crawl with a request window](docs/journal-window.md), [find an enclosing element](docs/query.md#find-the-nearest-enclosing-element) and [wait for several API responses](docs/browser.md#wait-for-several-responses-from-one-interaction). |
| [0.41](https://github.com/mstuart/blood-spider/releases/tag/v0.41.0) | [Check saved table headings](docs/memory.md#how-spider-resolves-disagreements), [schedule requests from your client](docs/integrations.md#schedule-concurrent-requests), [match a path inside `:has()`](docs/query.md#select-a-parent-with-a-specific-child-path) and [replace an export file safely](docs/pipeline.md#replace-an-export-file-safely). |
| [0.40](https://github.com/mstuart/blood-spider/releases/tag/v0.40.0) | [Check the currency, unit and variant](docs/adaptive.md#check-a-price-when-the-sku-stays-the-same), [wait for every row](docs/browser.md#wait-for-all-rows-on-each-page) and [pick one match across several lists](docs/query.md#select-one-match-across-several-parents). |
| [0.39](https://github.com/mstuart/blood-spider/releases/tag/v0.39.0) | [Crawl listings and details](docs/detail.md), [check product identity](docs/adaptive.md#catch-a-price-from-a-different-product) and [read story bodies](docs/query.md#read-the-body-of-a-story). |
| [0.38](https://github.com/mstuart/blood-spider/releases/tag/v0.38.0) | [Check grouped table headers](docs/adaptive.md#check-a-table-with-grouped-headers), [read nested API rows](docs/browser.md#read-a-nested-array) and [reuse a JSON-LD worker](docs/integrations.md#reuse-a-json-ld-worker). |
| [0.37](https://github.com/mstuart/blood-spider/releases/tag/v0.37.0) | [Keep a Markdown worker open](docs/integrations.md#reuse-a-markdown-worker), [advance through duplicate pages](docs/browser.md#continue-past-a-page-of-duplicates) and [check price evidence](docs/discover.md#check-a-price-before-you-import-it). |
| [0.36](https://github.com/mstuart/blood-spider/releases/tag/v0.36.0) | [Detect a recycled table key](docs/adaptive.md#detect-a-recycled-row-key), [read scanned PDF pages](docs/documents.md#read-scanned-pdf-pages) and [process JSON-LD in batches](docs/jsonld.md#read-several-saved-pages). |
| [0.35](https://github.com/mstuart/blood-spider/releases/tag/v0.35.0) | [Check ARIA column headings](docs/adaptive.md#detect-a-recycled-aria-grid-cell), [match indeterminate controls](docs/query.md#match-indeterminate-controls-in-saved-html) and [check the journal before resuming](docs/journal.md#resume-a-journal-from-an-earlier-version). |
| [0.34](https://github.com/mstuart/blood-spider/releases/tag/v0.34.0) | [Resolve links across different sites in one batch](docs/integrations.md#resolve-links-from-different-page-urls), [wait for a specific API request](docs/browser.md#distinguish-requests-to-the-same-path) and [preserve exact prices](docs/pipeline.md#preserve-exact-prices). |
| [0.33](https://github.com/mstuart/blood-spider/releases/tag/v0.33.0) | [Check a label against its browser row](docs/browser.md#match-a-label-to-its-row) and [identify merged spreadsheet headings](docs/documents.md). |
| [0.32](https://github.com/mstuart/blood-spider/releases/tag/v0.32.0) | [Catch a control that moved to another form](docs/adaptive.md#check-which-form-owns-a-control) and [read older news layouts](docs/articles.md). |
| [0.31](https://github.com/mstuart/blood-spider/releases/tag/v0.31.0) | [Resolve feed links](benchmarks/feed_bases/) and [include presentation notes](docs/documents.md). |

<details>
<summary>Earlier changes from 0.14 through 0.30</summary>

## What changed in 0.30

- [Check the group around an input](docs/adaptive.md#check-a-named-aria-group) before using the value. An unchanged label can belong to the wrong address.
- [Resume partially leased work](docs/frontier.md) and honor a server's retry deadline even when it exceeds the remaining lease.
- Skip link-heavy sidebars after the story with [`markdown --main`](docs/query.md#keep-the-main-content). See [the comparison on 388 known pages](benchmarks/webmain/COLUMNS.md).
- [Build a Linux container](docs/docker.md) on ARM64 or x86-64.

## What changed in 0.29

- Keep code language labels and link destinations when converting [HTML to Markdown](docs/query.md#convert-a-page-to-markdown). Compare [12 documentation examples](benchmarks/markdown/) and [388 known web pages](benchmarks/webmain/STRUCTURE.md).
- [Require one nonblank price per row](docs/browser.md#require-a-single-price-per-row) in a browser plan or live session. A duplicate price blocks collection until the page settles or the round times out.
- Read [Word footnotes and endnotes](docs/documents.md) with the location of the first referring paragraph.
- [Bound batch execution time](docs/integrations.md) in the Python, Node.js and Rust clients, even if a wrapper leaves its pipes open.
- [Stop a pipeline worker](docs/pipeline.md) if a stalled renewal puts its lease at risk.

## What changed in 0.28

- [Stream HTTPS results](docs/rolling.md#read-https-pages-as-they-arrive) as each page becomes available in a large request window. Check the exit status before publishing partial rows.
- [Check a form field and its group](docs/adaptive.md#check-a-form-field-against-its-label) to catch a switch from shipping to billing when both inputs use the same postal code label.
- [Select a link by its full text](docs/query.md) with `//a[normalize-space(.)='Buy now']/@href`. The label can span multiple elements.
- [Retry an interrupted queue handoff](docs/frontier.md) without waiting for lease expiry when Spider can prove the receiver never got a complete claim.
- Recover deeply formatted stories and long chapter directories with [`markdown --main`](docs/query.md#keep-the-main-content).

## What changed in 0.27

- Keep four connections busy when one page is slow. Try [rolling requests for HTTP](docs/rolling.md) or [a larger request window for HTTPS](docs/https.md#refill-a-larger-https-window). The worker still checks for backoff instructions before starting more requests.
- [Read the main content or repair HTML](docs/integrations.md#keep-just-the-main-content-or-repair-saved-html) in Python, JavaScript or Rust. You can pass a single saved page or a batch of pages.
- Use [`spider_read`](docs/pages/guide.md#connect-an-mcp-client) to turn HTML into Markdown or read an article or directory through MCP. The tool only processes the HTML in the call.
- [Wait for content inside a frame](docs/browser.md#authorize-assets-and-frames) even if the page replaces the entire iframe while loading.
- [Read XLSX workbooks](docs/documents.md) that contain blank cells saved by openpyxl, without losing the other values in the worksheet.

[Compare throughput and memory](benchmarks/refill_memory/RESULTS.md) on small and large responses. [Check extraction accuracy on 212 pages from 147 sites](benchmarks/webmain/PROSPECTIVE_RESULTS.md).

## What changed in 0.26

- Check for a [change of fare or billing group](docs/adaptive.md#check-a-form-field-against-its-label) when an input sits inside its label or a fieldset. Existing snapshots work.
- Use [`shadow: true`](docs/browser.md#collect-rows-by-key) on a collection field to read a price or identifier inside an open web component.
- Check [CSS `:empty`](docs/query.md#match-empty-elements) selectors that used to match elements containing spaces. For exact class separators in a saved page, use [`--repair-html`](docs/query.md#preserve-class-separators-in-saved-html).
- Read [deeply nested documents and article bibliographies](benchmarks/webmain/REFINEMENT.md) with `markdown --main`. One input over 2 MiB needs `--large-file` too.
- Recover [expired work](docs/frontier.md) while another site is waiting for its crawl delay. Compare the [effects of uneven response times](benchmarks/window_tail/) on HTTP and HTTPS requests.

## What changed in 0.25

- Run [`markdown --main`](docs/query.md#keep-the-main-content) to keep headings, links, tables and code while removing common navigation. Use `--large-file` for one saved file up to 4 MiB.
- Try [`--repair-html`](docs/query.md#repair-common-html-omissions-in-saved-pages) if a saved list merges two entries or a repeated attribute gives you a different value from the browser.
- [Queue workers](docs/frontier.md) now return unstarted work when the local HTTPS helper fails to launch. Other workers can claim those visits immediately.
- [Client sessions](docs/integrations.md#reuse-a-worker-across-batches) reject unexpected recovery in strict mode. Python releases inherited pipes after a fork and Rust reports early worker exit.

See [the first comparison with Trafilatura on 176 mixed pages](benchmarks/webmain/RESULTS.md) and [the follow-up measurements](benchmarks/webmain/DEVELOPMENT.md).

## What changed in 0.24

- [Preserve URL parameters](docs/query.md#preserve-query-parameters) such as `&region=US` in links and attribute queries. Generated CSS paths also distinguish top-level elements from nested copies.
- [Check a form field against its label](docs/adaptive.md#check-a-form-field-against-its-label). If `Adult fare` becomes `Child fare`, a saved layout can now withhold the value even when the input ID stays the same.
- [Collect a changing list](docs/browser.md#collect-a-changing-list) in smaller steps with `scrollBy`, including inside a `scrollContainer`.
- [Read chart data and table positions](docs/documents.md) from Office files and check PDF pages for form fields.
- [Compare HTTPS window sizes](benchmarks/poolstore/). The opt-in Linux memory store now works when the window has as many requests as available jobs.

## What changed in 0.23

When one site times out on `robots.txt`, [the local queue worker](docs/frontier.md) records the failed visits and continues with other sites. Retry them with `frontier requeue`. An expired lease still leaves work pending.

The article reader recognizes more [sectioned stories and older layouts](docs/articles.md#check-for-missing-sections). [Compare the revised outputs](benchmarks/prospective/DEVELOPMENT.md) with the first score on the same pages.

## What changed in 0.22

On [295 previously unscored articles](benchmarks/prospective/RESULTS.md), Spider matched 57 exactly and returned six empty results. Trafilatura matched 39 exactly and had higher mean word F1. Both Spider versions returned the same text on every page.

The article reader can recover a story inside a sharing panel and handle a malformed browser conditional that hides the start of a page. [Check all 492 previously scored articles](benchmarks/unseen/body.md), including the 23 that used to return no text.

For repeated extraction, Spider now indexes a saved baseline when the batch starts. This helps when each new page contains only a few of the saved keys. [Compare four workloads](benchmarks/indexing/) before deciding how to split a batch.

## What changed in 0.21

Reuse one extraction worker across batches in Python, Node.js or Rust. [Open a session](docs/integrations.md#reuse-a-worker-across-batches) when pages arrive over time and use the same schema or saved layout. [Compare the timings](benchmarks/sessions/) with starting a fresh worker for each batch.

## What changed in 0.20

[Compare the latest saved-page measurements](benchmarks/titles/). Ten readers extracted 10,000 titles each. A separate test checks prices after a layout change.

- [Check text for drift](docs/memory.md#check-the-text-inside-a-matched-element) when an unchanged wrapper contains deleted or hidden values.
- [Use a predicate after a position](docs/query.md) to test the first or last sibling. Predicate order matters.
- [Check API identifiers](docs/browser.md#wait-for-an-api-response) before relying on numeric browser waits. Spider rejects integers that JavaScript cannot represent safely.
- [Release an abandoned claim](docs/frontier.md#release-an-abandoned-claim) once you know the worker stopped. A late reply cannot overwrite the replacement worker's result.

## What changed in 0.19

**Reduce noise on directories.** Compare `spider collection examples/catalog-controls.html --text` with the same command plus `--filter-controls`. On [90 previously measured pages](benchmarks/controls/), filtering improved word F1 on 55 pages and reduced it on seven. Compare your results before turning it on for a full crawl.

**Read a larger saved file.** Add `--large-file` to `article FILE` or `collection FILE` to read trusted local HTML up to 4 MiB. In [reader batches](docs/pages/api.md#process-saved-pages-in-a-batch), that flag also raises the HTML limit. The encoded JSON string must still fit in 4 MiB. Network limits stay unchanged.

**Transfer large HTTPS responses on Linux.** An optional [memory-backed transfer](docs/https.md#transfer-large-responses-on-linux) can reduce copying. Read the access and memory warnings before enabling it.

## What changed in 0.17

If your site serves several versions of the same page, [approve the layouts](docs/memory.md) and check an archive in one process with `batch extract --memory`. Each frame starts with the same approvals. Reading a page never adds a new layout. The [Python, JavaScript and Rust clients](docs/integrations.md#use-several-approved-layouts) expose the same rule.

The [comparison on 330 previously unscored articles](benchmarks/reserved/) found that Spider 0.16 missed ten. Its mean word F1 was 0.9225. Trafilatura returned text for every page and scored 0.9413. We now use those 330 pages for regression tests. A [second check for populated layout placeholders](benchmarks/slots/) recovered two articles and brought Spider’s mean word F1 to 0.9284.

## What changed in 0.16

**Check an archive with one process.** Use [`batch extract`](docs/pages/api.md#check-multiple-fields-on-each-page) to read typed rows, compare every page to a saved baseline and keep field statuses. The [Python, Node.js and Rust clients](docs/integrations.md#check-typed-rows-against-a-saved-page) support the same checks.

```sh
python3 -c 'import json, pathlib
for name in ("original", "changed"):
    print(json.dumps(pathlib.Path(f"examples/{name}.html").read_text(encoding="utf-8")))' |
  ./spider batch extract --schema examples/product.json
```

The first reply includes a price of 29. In the second, the selector and the witness disagree. The price is `null` and its status is `conflict`. Expect exit code 1. To check whether a value still belongs to its original label, use a [saved baseline](docs/adaptive.md). In [seven timed rounds on 32 saved pages](benchmarks/checked/), baseline recovery took a median of 5.98 ms in two batches and 56.96 ms in separate CLI calls. A custom lxml reader running inside Python took 3.03 ms. Both returned the same 222 valid prices.

**Keep a local copy of crawl results.** A later task can finish first. [`frontier changes`](docs/frontier.md#sync-results-while-workers-continue) gives you a cursor that follows completed writes. Save it in the same transaction as the rows you apply. The [late completion comparison](benchmarks/changes/) checks the copy against a complete export.

**Keep less HTML in memory.** Streaming crawls can release consumed pages when no checkpoint needs them. On [large local pages](benchmarks/sustained/), the 0.16 build reduced peak memory in all 72 paired comparisons. On a 129-page crawl, HTTP finished faster and HTTPS took longer in both runs.

**Read past repeated previews.** The reader can now skip groups of preview cards embedded in prose. [One previously scored article changed](benchmarks/cards/). It contained 1,282 fewer extra words and lost 27 matching words. The reader still included unrelated text.

## What changed in 0.15

- **Check which price you collected.** Spider compares [grouped headers and linked labels](docs/adaptive.md#check-a-table-with-grouped-headers) with the saved page. On [294 generated field checks](benchmarks/associations/), `--recover-at 75` returned all 222 valid prices and withheld all 72 ambiguous or missing ones. Version 0.14 published 210 incorrect prices. Test recovery against your own layouts before enabling it.
- **Wait for the right response.** Add [`waitApi` to a browser plan](docs/browser.md) to wait for a declared field after an action. The [stock plan](examples/browser-api.json) waits for availability.
- **Retry transient crawl failures.** Use [`frontier requeue`](docs/frontier.md) to return eligible failures to the queue without restarting completed work.
- **Read deeper documents.** The article reader handles up to 1,024 open elements. On the [150-page replay](benchmarks/depth/), one page changed. It now returns relevant text mixed with unrelated passages. Mean word F1 improved and four-word sequence F1 declined.

## What changed in 0.14

- Use [native XPath unions](docs/query.md) to combine selectors. For example, `./spider extract examples/original.html --xpath '//h1 | //h2' --values` returns each matching element once in document order. To combine different projections such as `//a/@href | //img/@src`, use the [XPath 1.0 command](docs/xpath.md).
- The reader checks a skipped layout again when it finds no article text. The new pass recovered 10 of 33 previously missed articles in the [Dragnet regression check](benchmarks/unseen/diagnostics.md#replay-the-014-changes). On [150 new WCXB articles](benchmarks/wcxb/), Spider matched 0.13 at 0.9505 mean word F1. Trafilatura scored 0.9681.
- The crawler uses less memory for [large response bodies](benchmarks/bodies/). The [bulk import benchmark](benchmarks/ingest/) measures time to add URLs to the disk queue, including workloads with many origins.

</details>

## When to use a request window

Try `--window 16` when fetching many pages from one level. For large HTTP responses, [give each worker a connection](docs/rolling.md#give-each-worker-a-connection) with `--rolling-per-worker`. For a site with occasional slow responses, [compare fixed windows and rolling HTTP](docs/rolling.md) at the same concurrency. In [504 local crawls](benchmarks/sustained/COMPARE.md) we tested an earlier refill and rejected it. It won only 35 of 72 pairs against the existing schedule.

If a slow response regularly stalls a batch, try [a request window](docs/https.md#keep-requests-moving-when-some-pages-are-slow) on a site that permits concurrent requests with no delay. Keep four requests in flight and queue up to 16 URLs at the same depth.

```sh
./spider crawl https://example.org/ --https-pool ./spider-pool \
  --jobs 4 --window 16 --delay-ms 0 --retries 0 --depth 1 --limit 17 --stream
```

On a [65-page local crawl](benchmarks/windows/) with mixed response times, the median for Spider 0.13 fell from 250 to 155 ms over HTTP and from 287 to 178 ms over HTTPS. Each comparison used six paired rounds at the same concurrency. Uniform HTTP responses took 124 ms with fixed batches and 128 ms with a window. Keep fixed batches for cookies, retries, automatic throttling or checkpoints.

For large persistent crawls, compare [queue costs at one million URLs](benchmarks/scale/). A local worker can now visit another origin while one waits. Use [`--robots-ttl-ms`](docs/frontier.md#control-the-workload) to reuse a policy briefly within a worker.

## Performance on 0.12

The [0.12 benchmarks](benchmarks/field/) measure one million queued URLs, title extraction on 10,000 Rust documentation pages, verified HTTP and HTTPS crawls, Chromium startup, crash recovery and multilingual article quality. Each task checks the output before reporting a time. The [raw results](benchmarks/field/results/) include unsuccessful extractions and memory samples.

| Task | Spider 0.12 | Comparison |
| --- | ---: | --- |
| [Read 10,000 titles](benchmarks/field/#extract-10000-titles) | 0.568 s | Spider 0.11 took 0.566 s and Selectolax took 2.419 s. All readers matched every title. |
| [Read 1,018 articles](benchmarks/field/multilingual.md) | 0.9331 F1 | Trafilatura scored 0.9230. Spider kept fewer unwanted passages and missed seven more wanted passages. |
| [Crawl 1,000 local pages](benchmarks/field/peer.md) | 1,306 HTTP and 746 HTTPS pages/s | The asynchronous Python client reached 993 HTTP and 944 HTTPS pages/s. |
| [Import 1.1 million seeds](benchmarks/field/#load-the-queue) | 19.63 s | The queue retained 1 million distinct URLs with a peak of 23.7 MiB. No pages were downloaded. |

These are local measurements on a shared Linux host. The table shows three-run medians for speed comparisons. A [nine-round repeat](benchmarks/field/results/repeat-peer.json) reversed the HTTP and HTTPS rankings. Spider reached 997 HTTP and 1,132 HTTPS pages/s. Most title pages have similar markup. Both article readers have used the passage labels during development. Check your own sites before choosing a reader or sizing workers.

## Catalog extraction speed

On [40 saved album reviews](benchmarks/catalog/), five libraries returned the same 200 values on every pass. Median times include five queries for artist, album, score, review URL and cover URL.

| Library | Parse and query | Reuse a parsed tree |
| --- | ---: | ---: |
| Blood Spider 0.9.0 | 0.1485 ms | 0.0508 ms |
| goquery 1.14.0 | 0.9268 ms | 0.1851 ms |
| lxml 6.2.1 | 1.2232 ms | 0.5774 ms |
| Scrapling 0.5.4 | 1.6244 ms | 0.8149 ms |
| Cheerio 1.2.0 | 4.5739 ms | 0.9059 ms |

These are warm runs on one saved page on a shared Linux host. The benchmark excludes startup and network time. See [all samples and p95](benchmarks/catalog/spider-0.9.0.json).

## Extraction accuracy

### First comparisons on unfamiliar sites

| Sample | Reader and metric | Spider | Trafilatura 2.4 |
| --- | --- | ---: | ---: |
| [625 Russian news pages on 105 sites](benchmarks/ispras/RESULTS.md) | 0.39 prose text, word F1 averaged by site | 0.8328 | 0.8652 |
| [191 news articles on 97 sites](benchmarks/publishers/RESULTS.md) | 0.37 main Markdown against edited article text, word F1 averaged by site | 0.8011 | 0.9233 |
| [5,593 mixed pages on 4,611 sites](benchmarks/regions/RESULTS.md) | 0.33 main Markdown against annotated HTML, word F1 averaged by site | 0.7947 | 0.8180 |
| [1,171 news pages on 385 sites](benchmarks/daniel/RESULTS.md) | 0.28 article text, word F1 averaged by site | 0.8785 | 0.8535 |
| [212 mixed pages on 147 sites](benchmarks/webmain/PROSPECTIVE_RESULTS.md) | 0.26 main Markdown, word F1 averaged by page | 0.8260 | 0.8699 |

The samples represent different tasks. On Russian news, the paired 95% interval for Spider minus Trafilatura was −0.0740 to +0.0043. On the 4,611-site comparison it was −0.0296 to −0.0173. Spider had three errors and three empty results on those mixed pages. On the 97-site comparison, Spider matched more reference words and returned substantially more extra text. The 385-site sample dates from 2011–2012.

In a separate [pilot on technical writing](benchmarks/technical/), all three readers returned text for all 13 articles. With equal weight per site, word F1 was 0.9824 for Spider 0.43, 0.9846 for Trafilatura and 0.9968 for Mozilla Readability. Eleven pages came from one publisher. The pilot includes linked lists and code samples but covers only three sites.

### After reviewing the articles

After we reviewed the [13 technical articles](benchmarks/technical/), Spider 0.46 recovered 483 missing words on ten pages from one publisher. Site-average word F1 rose to 0.9975. Trafilatura still recovered the AgStack guide more precisely. These pages are now part of the development set.

We used these pages to improve Spider. Check a fresh sample from your own sites before choosing a reader. The table gives each site equal weight.

| Sample | Reader and metric | Spider | Trafilatura 2.4 |
| --- | --- | ---: | ---: |
| [625 Russian news pages](benchmarks/ispras/RESULTS.md#compare-later-builds) | 0.45 prose text, word F1 | 0.8929 | 0.8652 |
| [191 newer news articles](benchmarks/publishers/PROSE.md#check-for-regressions-in-045) | 0.45 prose Markdown, word F1 | 0.9447 | 0.9233 |
| [1,171 older news pages](benchmarks/daniel/LAYOUTS.md) | 0.45 prose text, word F1 | 0.8226 | 0.8535 |

Spider 0.45 returned text on all 625 Russian pages. It scored higher than Trafilatura on 58 sites, lower on 28 and tied on 19. We reviewed errors on this sample and used them to change the reader. The [first comparison](benchmarks/ispras/RESULTS.md) shows how Spider performed before those changes. On older pages the [article reader](benchmarks/daniel/DEVELOPMENT.md) can keep useful text the prose reader drops.

For other replays, see the [article reader on 97 sites](benchmarks/publishers/FOLLOWUP.md), [Markdown panels](benchmarks/webmain/PANELS.md) and [Markdown layouts on 5,593 pages](benchmarks/regions/LAYOUTS.md).

For mixed layouts, [compare both Markdown readers on 388 known pages](benchmarks/reader_throughput/#which-pages-changed-in-056). On one logical CPU, Spider 0.56 processed 311.4 attempts per second and Trafilatura processed 17.0. After two passes, median retained memory was 53.4 MiB and 129.5 MiB respectively, using proportional set size. Both readers returned Markdown on all 388 pages. Mean word F1 was 0.8563 for Spider and 0.8623 for Trafilatura.

### Article text

On [292 articles from 47 held-out domains](benchmarks/unseen/), Spider 0.13 and 0.12 had identical F1 of 0.8829. Trafilatura 2.4 scored 0.9239. Spider matched the reference exactly on 47 pages and returned no article on 33. Trafilatura had 29 exact matches and no empty results. Check for missing articles before using a new site in production.

We froze Spider 0.6 before evaluating 134 new fixtures. Spider scored **0.9733 precision** and **0.9076 recall**. Trafilatura returned text on all 134 pages, with **0.9448 precision** and **0.9213 recall**. Spider abstained four times. The difference in F1 on this set is inconclusive.

| Corpus | Spider 0.6 F1 | Trafilatura 2.4 F1 | 95% interval for the difference |
| --- | ---: | ---: | ---: |
| [134 new Readability fixtures](benchmarks/readability/) | 0.9393 | 0.9329 | −0.0150 to +0.0282 |
| [1,018 multilingual pages](benchmarks/quality/) | 0.9331 | 0.9230 | +0.0011 to +0.0192 |
| [181 Scrapinghub articles](benchmarks/quality/) | 0.9787 | 0.9597 | +0.0105 to +0.0288 |

The last two sets informed development. On multilingual pages Spider dropped 75 more unwanted snippets than Trafilatura but missed seven more required ones. Five pages yielded no text and one reached a resource limit. Spider 0.9 reproduced the [recorded text and statuses](benchmarks/quality/replay-0.9.0.json) on all 1,333 pages. On the 181 saved articles, [six timed passes](benchmarks/quality/throughput-0.9.0.json) yielded 372.0 pages/s for Spider 0.9 and 49.6 for Trafilatura. Each Spider page started a process. Python reused its interpreter.

### Earlier comparisons for Spider 0.5

On [116 previously unseen articles](benchmarks/articles/), the first reader scored **0.9571 F1** against Trafilatura 2.4.0’s **0.9591**. After we reviewed the errors, Spider reached **0.9765** on those same pages. This led the 37 results we scored, including 34 archived outputs. Only the first measurement was blind. In the final local timing run, Spider processed 313 pages/s and Trafilatura 50. Each Spider invocation started a process. Python reused its interpreter. Neither reader fetched pages.

On [1,018 different pages in 28 languages](benchmarks/snippets/), Spider first scored **0.9006 F1** against Trafilatura’s **0.9230**. We used 388 of those pages to improve the reader. On the remaining 630, Spider improved from **0.9018** to **0.9144** and Trafilatura scored **0.9216**. Spider kept nine fewer unwanted passages but missed 33 more required ones. This test checks specific passages to keep or exclude. The first test compares full word sequences. The scores measure different things. Check a sample from your own sources, especially pages with little continuous prose.

| [Reader](benchmarks/snippets/readers/) | F1 on the 630 remaining pages | F1 on all 1,018 pages |
| --- | ---: | ---: |
| Trafilatura 2.4.0 (Python) | 0.9216 | 0.9230 |
| Blood Spider 0.5.0 (Blood) | 0.9144 | 0.9167 |
| Readeck Readability 2.1.3 (Go) | 0.8983 | 0.8971 |
| Mozilla Readability 0.6.0 (JavaScript) | 0.8969 | 0.8955 |

### Typed fields

In the [table test](benchmarks/columns.py), we changed every value, reversed three rows and tried all 24 orders of four numeric columns. Spider 0.4 returned 216 wrong values out of 288. With the same snapshot, 0.5 withheld those 216 by default. At `--recover-at 75` it returned all 288 correctly. This requires clear column labels and stable row identity. See [which tables qualify](docs/adaptive.md).

On the [16 schedule revisions](benchmarks/real_spider/schedules.md), Spider 0.5.0 returned 12 correct times at `--recover-at 75`, up from four in 0.3.0. It withheld four and returned no wrong times. Scrapling 0.5.4 with adaptive CSS returned six correct, six wrong and four missing times using its default relocation settings.

| Local fixture | Valid answers | Correct in 0.4 | Correct in 0.5 | Wrong in 0.5 |
| --- | ---: | ---: | ---: | ---: |
| [Catalog fields](benchmarks/#extraction-accuracy) | 96 | 96 | 96 | 0 |
| [Price changes](docs/adaptive.md#reproduce-the-offline-comparison) | 13 | 10 | 10 | 0 |
| [Rail platforms](benchmarks/real_spider/departures.md) | 12 | 9 | 11 | 0 |
| Rail platforms with a witness | 12 | 5 | 8 | 0 |

The rail pages were held back for 0.4 and used as regression cases for 0.5. A witness reduced coverage when the second selector disappeared or matched more than once. Both schemas rejected all six invalid cases. These synthetic tests cannot predict accuracy on a new site. Start with automatic recovery off and keep examples of costly mistakes.

## Earlier performance tests

The [HTTPS comparison](benchmarks/real_spider/) uses a local server, one active request, 26 requests per crawl and 720 checked titles. The medians include startup, output and exit across 11 fresh processes per client.

| Client | Time per crawl | Connections |
| --- | ---: | ---: |
| Spider 0.4.0 with `--https-pool` | 29.2 ms | 1 |
| Spider 0.3.0 with `--https-pool` | 31.3 ms | 1 |
| Spider 0.4.0 default | 502.5 ms | 26 |
| Spider 0.3.0 default | 521.8 ms | 26 |
| Scrapling 0.5.4 Spider | 1,373.0 ms | 1 |

The helper reuses a TLS connection. The default launches curl per request. Python imports and scheduler waits contribute to the Scrapling result. Network latency and browser rendering can change the ranking.

In [20 local batches of 128 seeds](benchmarks/throughput/), persistent workers processed 99.04 seeds/s with one slot and 148.01 with four. Starting a process per seed yielded 70.45 and 135.91 respectively. The four-slot advantage was less consistent. Persistent workers won 11 of 20 paired rounds.

On the saved HTML benchmark, Spider 0.4 parsed and read 1,000 titles in a warm median of 0.3564 ms. Go with goquery took 4.8039 ms and Scrapling took 7.3563 ms. This test uses local HTML and excludes network and browser time.

See [the measurements, exact workloads and reproduction commands](benchmarks/) for all six libraries, cold starts, p95 and raw samples. These workloads omit JavaScript and public network latency.

## Scope

Spider uses [bsoup](https://github.com/dallas-ng/bsoup) for HTML and CSS, Blood's MCP packages for stdio, the native HTTP reactor for pooled plain HTTP requests, and curl for HTTPS, cookie jars and explicit request plans. The [optional Chromium adapter](docs/pages/guide.md#render-inline-javascript) renders inline scripts from a captured document with external requests blocked. For a site that fetches data dynamically, use the [live adapter](docs/browser.md) for same-origin GET requests or a [request plan](docs/request.md) for an approved endpoint.

The [Scrapling comparison](CAPABILITIES.md) explains the supported workflows and remaining differences. The adaptive checks use structural signals within each row. They can miss an error if both selectors point to the same wrong value. Review a representative set of pages before adopting a new schema.

## Verify a checkout

Run these commands from the repository root after building the CLI.

```sh
blood check --frozen
blood lint
blood test --engine native --frozen
python3 scripts/offline.py ./spider
python3 scripts/article.py ./spider
python3 scripts/jsonld.py ./spider
python3 scripts/discover.py ./spider
python3 scripts/pagination.py ./spider
python3 scripts/resilience.py ./spider
python3 scripts/journal.py ./spider
python3 scripts/filters.py ./spider
python3 scripts/refresh.py ./spider
python3 scripts/offline_journal.py ./spider
python3 scripts/audit.py ./spider
python3 scripts/request_api.py
python3 scripts/memory.py ./spider
python3 -I benchmarks/quality/run.py --verify
python3 -I benchmarks/readability/run.py --verify
python3 benchmarks/articles/throughput.py --current --verify
python3 benchmarks/columns.py ./spider --check
python3 benchmarks/check_extraction.py ./spider
python3 scripts/interactive.py ./spider
python3 scripts/network.py ./spider
python3 scripts/query.py ./spider
python3 scripts/workflows.py ./spider
python3 scripts/request.py ./spider
python3 scripts/jobs.py ./spider
python3 scripts/storefront.py ./spider
python3 scripts/mutations.py ./spider
python3 scripts/stream_limits.py ./spider
python3 benchmarks/verify.py
python3 benchmarks/spiders.py --verify
python3 scripts/webmcp.py ./spider
```

The [HTTPS tests](pool/README.md) also cover certificate verification and connection reuse. The network suite starts local servers on ephemeral loopback ports. Tests use [blood-proptest](https://github.com/mstuart/blood-proptest) to check 144 combinations of observed and expected prices.

The optional [MCP bridge tests](docs/webmcp.md#give-an-agent-one-browser-plan) require Node.js 24, Chromium and the locked dependencies in `bridge/` and `renderer/`. For the optional renderer tests, run `npm ci --prefix renderer --ignore-scripts`, then `python3 scripts/render.py ./spider` and `python3 scripts/browser.py ./spider` with a working Chromium sandbox. To build the docs, use Node.js 24 and Info-ZIP. In `docs/`, run `npm ci --ignore-scripts` and `npm run check`. Set `CHROMIUM_PATH` to an installed Chrome or Chromium executable, or run `npx playwright install chromium`. Then run `npm test`. Run `npm start` to read the site locally.

## License

[MIT](LICENSE) © 2026 mstuart. See the [third-party notices](THIRD-PARTY-NOTICES.md) for dependency licenses.
