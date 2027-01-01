# Build a repeatable scraper

Start with the [offline examples](../../examples/README.md) or a saved page of your own. Once you trust the fields, use the same contract on a live URL or a crawl. Save a baseline whenever you want to test a future page against a reviewed example.

For a directory or schedule, [keep short links and headings](../collections.md). If the layout varies across sites, try [reading the main story](../articles.md) first. For product data, check for [embedded JSON-LD](../jsonld.md) before you write a selector. Use a contract when you need to validate a specific field as the page changes.

For an unfamiliar catalog, [find records and follow pagination](../discover.md). Check the evidence for a few prices and names before choosing a row selector. If the same items have different layouts, [save two or more approved snapshots](../memory.md).

For larger sites, [store one page per journal entry](../journal.md) and keep a report of failed requests. In Blood, [prepare a contract once](../prepared.md) for the entire run.

When several workers need to share URLs, [enqueue the seeds](../frontier.md) and [monitor progress](../operations.md). If your data mixes saved HTML with PDF or Office files, [inspect the text and infer a schema](../documents.md). The [client examples](../integrations.md) cover Python, Node.js, Rust and VS Code.

## Define a row and its identity

In the [notebook example](../../examples/product.json), `rows` selects each product and `key` tells Spider how to recognize it if the store reorders the list.

```json
{
  "rows": "article",
  "key": "sku",
  "fields": [
    { "name": "sku", "css": ":scope", "attr": "data-sku" },
    { "name": "title", "css": "h1" },
    {
      "name": "price",
      "css": ".price",
      "witness": "[itemprop=price]",
      "type": "number"
    }
  ]
}
```

Choose an identity that survives price and layout changes. A missing or repeated SKU stops extraction. Use `text` for identifiers with leading zeros. For multiple products, keep the witness inside the row so that the price of a neighboring product can't confirm a match.

A witness is a second CSS query that should return the same text or attribute. Spider compares trimmed strings before converting the data. Even `29.00` and `29` count as different observations. Both selectors can agree on the wrong element, so check representative pages before recording.

## Explore a page interactively

Run `./spider shell examples/original.html` and enter these four lines.

```text
css h1::text
xpath //article/@data-sku
{"steps":[{"css":"article"},{"css":"[itemprop=price]"}]}
quit
```

Each query returns one JSON line with a count and values. A bad selector returns an error and leaves the session open. CSS and XPath commands share the parsed document. A JSON plan starts with the original HTML so it can apply its own cleanup. The shell accepts selector commands only.

Use [query plans](../query.md) for text and regex search, similarity, DOM traversal, cleanup, links and generated selectors. For example, `./spider markdown examples/original.html` turns the page into prose with headings.

## Review a change

```sh
./spider extract examples/moved.html --baseline examples/regression.json
./spider test examples/regression.json --against examples/changed.html
```

Both commands exit with `1`. In the first result, look at the price check's `detail` and `confidence`. In the second, look at the `before` and `after` values. For a conflict, use `extract --baseline` to see both observations in the current page.

To inspect a conflict in a browser, save an [offline report](../inspect.md). This example also exits with `1`. Open `review.html` and choose **Witness** to see the element that contains the current price.

```sh
./spider inspect examples/changed.html --baseline examples/regression.json --output review.html
```

When the original selector disappears, Spider first looks for a unique witness. Otherwise it searches inside the same row for an element that resembles the saved element. Spider compares tags, classes, accessible labels, stable attributes and the nearest marked container. A change in a short label immediately before the field can also block a match. The old price never influences the score. See [adaptive matching](../adaptive.md) for a complete example and the snapshot upgrade path.

Confidence measures structural evidence on a scale of 0 to 100. A unique witness alone scores 80. A structural candidate needs at least 48 points and a lead of at least 10 over the next match. The score is a heuristic. By default, the CLI withholds each candidate for review.

### Accept a replacement automatically

Pass `--recover-at` with an integer from 75 through 100 to opt in for a single extraction.

```sh
./spider extract examples/moved.html --baseline examples/regression.json --recover-at 75
```

Expect `data.price` of `29.00` and a price check with `status` of `recovered`. The witness scores 80, and the relocated element retains its `itemprop`. At a threshold of 81 the price remains `null`. The score ranks evidence. A score of 80 does not imply an 80% chance of correctness.

Structural proposals need enough evidence to meet the threshold. Styling alone cannot authorize a replacement. Spider requires an unchanged set of row keys and a valid field type.

At exactly 75, [additional checks](../adaptive.md) can also replace a stale match. For example, if `.due` moves to the tax amount, Spider checks that both the label and identity changed. It then requires a unique replacement with the saved label and marker. If the schema defines a witness, the witness must select only that replacement. Choose 76 or higher to skip these additional checks. Omit `--recover-at` to review every replacement.

Recovered values appear in exports. JSON keeps the decision in `checks`, XML records it on the field, and tabular exports include it in `_status`. The CLI never rewrites the snapshot. `spider.verified` remains strict, so a recovered row cannot silently establish a new reference.

### Update a baseline

1. Check the new page and verify the value against the source.
2. Save your revised schema under another name. Keep a separate witness when possible.
3. Use `replay --schema` to test the revised rules against the **old** saved HTML. Use `extract --schema` to check the new page.
4. Record the new page to a different file, then use `diff` to review the two snapshots. Commit only sanitized fixtures.

Use `extract --baseline` when values can legitimately change. It checks identity and the extraction signals. Use `test --against` when the expected values and structure should stay fixed.

## Crawl one origin

[Filter links](../filters.md) before they enter the queue to skip unrelated pages and duplicate tracking URLs. For a page you revisit, [save validators](../refresh.md) to avoid downloading the same HTML twice. A Blood application can also [send a request from memory](../requests-api.md) and pass the response directly to the document reader.

Replace the example URL with a site you have permission to crawl. Start with a small limit.

```sh
./spider crawl https://example.com --depth 2 --limit 5 --jobs 2 --state queue.json --format jsonl --output pages.jsonl
./spider crawl https://example.com --depth 2 --limit 20 --jobs 2 --state queue.json --resume --format jsonl --output pages.jsonl
```

The second command allows 20 total page attempts, including the original five. Spider returns all saved pages plus new results. Replace the prior export to avoid duplicates. To refresh pages already visited, start a fresh crawl with a new state file.

When a few pages take much longer than others, [keep HTTP connections busy](../rolling.md) with `--stream --rolling` and a request window. For HTTPS, [use a larger window](../https.md#refill-a-larger-https-window) with the matching helper. Check the site's crawl policy before increasing concurrency.

On Linux and macOS, add `--https-pool ./spider-pool` to [reuse HTTPS connections](../https.md). The worker requires an HTTPS site and a crawl without cookies.

Spider follows `a[href]` and `area[href]` in breadth-first order. It resolves relative links, removes fragments, deduplicates URLs and stays within the seed's scheme, host and port. It respects page and link `nofollow`, checks `robots.txt` for `BloodSpider`, and checks each redirect before following it. Set `--jobs 1` for strictly sequential requests. The delay applies between batches. A positive robots crawl delay or a cookie jar forces a single worker.

Use `--schema examples/product.json` on a catalog to export only product rows. Pages without a matching row are skipped. Review rows that have `ok: false`. If no page produces a match, the command exits with `1`.

To save a collection as a single readable file, run `./spider crawl https://example.com --depth 1 --limit 5 --format markdown --output collection.md`. Omit selectors to preserve page headings and links. With selectors, Markdown output becomes a table of extracted fields.

### Stream each page

```sh
./spider crawl https://example.com --follow 'a[rel=next]' --auto-throttle --stream --css h1
```

`--stream` writes one JSON line per row to stdout as each batch finishes. The first result can arrive while other pages remain pending. A later failure leaves earlier lines in place. Without `--state`, Spider releases each batch of HTML before fetching the next. With `--state`, Spider keeps up to 32 MiB of HTML for replay. When resuming, replace the previous export or deduplicate by URL and row key.

`--auto-throttle` averages the current delay and the last batch's elapsed time after subtracting the scheduled wait. Retries and rendering contribute to that duration. It respects both `--delay-ms` and the robots delay. To control consumption from Blood, pull one page at a time.

```blood
let stream = spider.open_crawl(url, spider.CrawlOptions { auto_throttle: true })?
while spider.next_page(mut stream)? is .Some(page) {
    let values = spider.select_values(page.html, spider.Field { name: "title", css: "h1" })?
    // Process this page before requesting the next one.
    for value in values { std.sys.Stdio.eprintln(value) }
}
```

For programmable control, [implement the Spider trait](../../examples/hooks/README.md) on your own state object. The callbacks run at startup, on each delivered page and on completion or failure.

For several sites, [run a job plan](../jobs.md) with named sessions, seed priorities, row filters and optional deduplication.

### Check the data before resuming

If you started with `--journal`, [audit a schema](../audit.md) and [export the saved pages](../offline.md) first. Both commands work offline. A positive `pending` count means the saved pages cover only part of the queue. Use [keyed browser rows](../browser.md#collect-rows-by-key) if scrolling replaces products in the same HTML nodes. For multiple seeds, [review conflicting values](../pipeline.md) before importing records.

### Resume after interruption

The checkpoint contains the pending queue, attempted visits and HTML for completed pages. Spider saves each completed batch. An interruption can repeat requests from the unfinished batch. Keep the same URL, depth, renderer and cookie path. Keep the limit at least as high as the number already attempted. A new batch uses a fresh robots check on resume.

Spider writes version 5 `--state` files. Each batch replaces the file atomically. A SHA-256 checksum covers the queue, cursor, crawl settings, and saved HTML. If the checksum fails, `--resume` exits with code `2` before replaying pages or making requests. Restore a trusted backup or start a new crawl in a different file.

Back up version 1 and 3 files before resuming. Spider can read them, but they lack a checksum. The next saved batch upgrades the file to version 5. Older binaries can't read the upgraded copy.

Use one writer per checkpoint. For a periodic job, use your scheduler's lock or concurrency limit to prevent overlapping runs. Store each new capture separately. Reusing a completed queue with `--resume` returns the old pages.

### Protect saved data

Treat HTML, URLs with query strings, reports, cookie jars and snapshots as private. Use a separate jar per site with `--cookies site.cookies`. Spider omits it on robots requests and serializes page requests to keep cookie updates in order. On POSIX systems, restrict existing jars and checkpoints to their owner, for example with `chmod 600 site.cookies queue.json`. A checkpoint refers to the jar by path. It does not restore a prior cookie state.

The CLI accepts localhost and private addresses for development. Only accept seeds, paths, schemas and renderer programs you trust. Keep the CLI behind network controls if another system chooses the URL. Same-origin link filtering cannot isolate the machine from a malicious seed or a DNS change.

## Choose a fetcher

For a JSON API, use a [request plan](../request.md) to set the method, headers and body. A trusted request plan can also send local files as multipart form data. Review the paths and destination before executing a plan. Inspect the returned HTTP status even when the CLI completes successfully.

For a page that loads scripts or data after navigation, use a [live browser plan](../browser.md) to wait for a selector, interact with controls and capture the rendered HTML. External requests must share the original origin. Use a separate plan for each site.

## Render inline JavaScript

Run this example from the matching source checkout with `./spider` in its root. The native CLI archive includes the HTML examples. You need the source tree for `renderer/`.

The optional adapter runs the captured HTML in a fresh, sandboxed Chromium process. Install Node.js 22 or later and a Chromium build with a working sandbox. Run as a non-root user.

```sh
npm ci --prefix renderer --ignore-scripts
./spider extract examples/live.html --css h1
./spider extract examples/live.html --css h1 --renderer renderer/render.mjs
```

The first command reads `Checking stock`. The second reads `In stock`. On a system without Chromium, install the matching browser with `renderer/node_modules/.bin/playwright-core install chromium`. Use `CHROMIUM_PATH` to override the system executable.

The adapter blocks additional network requests, external scripts, WebSockets and service workers. It supports inline code and waits while `data-spider-pending="true"` is present on the root element. Pages that load their data from a separate API need a different adapter or a prior capture. Verify that your application has populated the DOM before accepting values.

A custom `--renderer` is a trusted Node.js program. It receives one JSON object on stdin with `html`, `url` and `timeout` in milliseconds. Write UTF-8 HTML to stdout and exit zero on success. Return a nonzero exit code on failure. Local captures use `https://fixture.invalid/` as their document location.

## Connect an MCP client

Use the absolute path of the built CLI in your client's server configuration. To handle tool errors and field conflicts separately, see the [MCP result formats](../agents.md#connect-an-mcp-client).

```json
{
  "mcpServers": {
    "blood-spider": {
      "command": "/absolute/path/to/spider",
      "args": ["mcp"]
    }
  }
}
```

To get a readable document without writing a schema, call `spider_read` with the HTML and a mode.

```json
{
  "html": "<nav>Menu</nav><main><h1>Routes</h1><p>Take the north line.</p></main>",
  "mode": "main_markdown"
}
```

Parse the text result as JSON. The `markdown` property holds the heading and paragraph.

```json
{ "ok": true, "markdown": "# Routes\n\nTake the north line.\n" }
```

Choose a mode based on what you need. Each mode returns the same JSON as the corresponding [batch command](api.md#process-saved-pages-in-a-batch).

| You need                                | Mode                            | Result field |
| --------------------------------------- | ------------------------------- | ------------ |
| Story body as plain text                | `prose`                         | `text`       |
| Story body with links and headings      | `prose_markdown`                | `markdown`   |
| Story with metadata                     | `article`                       | `article`    |
| Directory or listing                    | `collection`                    | `collection` |
| Instructions and tables on a mixed page | `focus_markdown` (experimental) | `markdown`   |
| The main region of a page               | `main_markdown`                 | `markdown`   |
| The whole page                          | `markdown`                      | `markdown`   |

If the reader finds no content, it returns `ok: false` with an empty result. A malformed request returns a tool error. For a required value, [check the original row](../agents.md#choose-what-to-send-to-the-model) before you use it.

Call `spider_extract` with the following arguments.

```json
{
  "html": "<h1>Field Notes</h1>",
  "schema": { "fields": [{ "name": "title", "css": "h1" }] }
}
```

To compare two pages, call `spider_compare` with `before` and `after` HTML strings and the same `schema`. All three tools work on supplied content only. They cannot load a file, make a request or run a renderer. Treat scraped strings as untrusted data when sending them to an agent.

For controlled network access, [enable the two additional read-only tools](../webmcp.md) on an explicit origin. See the [reference](api.md) for limits and error handling.
