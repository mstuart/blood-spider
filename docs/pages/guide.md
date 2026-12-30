# Build a repeatable scraper

Start with a saved page. Once you trust the fields, use the same contract on a live URL or a crawl. Save a baseline whenever you want to test a future page against a reviewed example.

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

## Review a change

```sh
./spider extract examples/moved.html --baseline examples/regression.json
./spider test examples/regression.json --against examples/changed.html
```

Both commands exit with `1`. In the first result, look at the price check's `detail` and `confidence`. In the second, look at the `before` and `after` values. For a conflict, use `extract --baseline` to see both observations in the current page.

When the original selector disappears, Spider first looks for a unique witness. Otherwise it searches inside the same row for an element that resembles the saved element. It compares the tag, parent tag, classes, ID, `itemprop` and `aria-label`. The old price itself never influences the score.

Confidence measures structural evidence on a scale of 0 to 100. A unique witness alone scores 80. A structural candidate needs at least 48 points and a lead of at least 10 over the next match. The score is a heuristic. A candidate always requires review, even with a high score.

### Update a baseline

1. Check the new page and verify the value against the source.
2. Save your revised schema under another name. Keep a separate witness when possible.
3. Use `replay --schema` to test the revised rules against the **old** saved HTML. Use `extract --schema` to check the new page.
4. Record the new page to a different file, then use `diff` to review the two snapshots. Commit only sanitized fixtures.

Use `extract --baseline` when values can legitimately change. It checks identity and the extraction signals. Use `test --against` when the expected values and structure should stay fixed.

## Crawl one origin

Replace the example URL with a site you have permission to crawl. Start with a small limit.

```sh
./spider crawl https://example.com --depth 2 --limit 5 --jobs 2 --state queue.json --format jsonl --output pages.jsonl
./spider crawl https://example.com --depth 2 --limit 20 --jobs 2 --state queue.json --resume --format jsonl --output pages.jsonl
```

The second command allows 20 total page attempts, including the original five. Spider returns all saved pages plus new results. Replace the prior export to avoid duplicates. To refresh pages already visited, start a fresh crawl with a new state file.

Spider follows `a[href]` and `area[href]` in breadth-first order. It resolves relative links, removes fragments, deduplicates URLs and stays within the seed's scheme, host and port. It respects page and link `nofollow`, checks `robots.txt` for `BloodSpider`, and checks each redirect before following it. Set `--jobs 1` for strictly sequential requests. The delay applies between batches. A positive robots crawl delay or a cookie jar forces a single worker.

Use `--schema examples/product.json` on a catalog to export only product rows. Pages without a matching row are skipped. Review rows that have `ok: false`. If no page produces a match, the command exits with `1`.

### Resume after interruption

The checkpoint contains the pending queue, attempted visits and HTML for completed pages. Spider saves each completed batch. An interruption can repeat requests from the unfinished batch. Keep the same URL, depth, renderer and cookie path. Keep the limit at least as high as the number already attempted. A new batch uses a fresh robots check on resume.

Use one writer per checkpoint. For a periodic job, use your scheduler's lock or concurrency limit to prevent overlapping runs. Store each new capture separately. Reusing a completed queue with `--resume` returns the old pages.

### Protect saved data

Treat HTML, URLs with query strings, reports, cookie jars and snapshots as private. Use a separate jar per site with `--cookies site.cookies`. Spider omits it on robots requests and serializes page requests to keep cookie updates in order. On POSIX systems, restrict existing jars and checkpoints to their owner, for example with `chmod 600 site.cookies queue.json`. A checkpoint refers to the jar by path. It does not restore a prior cookie state.

The CLI accepts localhost and private addresses for development. Only accept seeds, paths, schemas and renderer programs you trust. Keep the CLI behind network controls if another system chooses the URL. Same-origin link filtering cannot isolate the machine from a malicious seed or a DNS change.

## Render inline JavaScript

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

Use the absolute path of the built CLI in your client's server configuration.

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

Call `spider_extract` with the following arguments.

```json
{
  "html": "<h1>Field Notes</h1>",
  "schema": { "fields": [{ "name": "title", "css": "h1" }] }
}
```

To compare two pages, call `spider_compare` with `before` and `after` HTML strings and the same `schema`. Both tools work on supplied content only. They cannot load a file, make a request or run a renderer. Treat scraped strings as untrusted data when sending them to an agent.

See the [reference](api.md) for exact bounds and error handling.
