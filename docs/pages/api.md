# Reference

Blood Spider 0.70.0 targets Blood 0.0.27. Run the examples from the folder containing the [downloaded CLI](start.md#download-the-cli) or your [local build](start.md#build-the-cli). Run `./spider --help` to list commands. If `spider` is on your `PATH`, use `spider` in place of `./spider`. The [guide](guide.md) covers worked examples.

In the **unreleased build**, use `./spider crawl --help` or `./spider help crawl` for one command. Replace `crawl` with any command below.

## CLI commands

`INPUT` is a local UTF-8 HTML file or an HTTP(S) URL. A `SNAPSHOT` is a JSON file made by `record`. Spider reads [version 1 and 2 snapshots](../adaptive.md#use-existing-snapshots) and writes version 2. For commands that support it, `--output FILE` replaces the destination file. Omit it to write to stdout. Diagnostics go to stderr.

| Command                                                              | Result                                                                                                                                                             |
| -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `frontier enqueue DIR [--depth N]`                                   | Add one URL per line from stdin to a [persistent queue](../frontier.md).                                                                                           |
| `frontier work DIR [--limit N] [--css SELECTOR] [--robots-ttl-ms N]` | Fetch and store values. Use `--adaptive` and `--pressure FILE` to [bound concurrency](../operations.md).                                                           |
| `frontier claim DIR`, `frontier execute -`, `frontier complete DIR`  | [Distribute a batch](../frontier.md#distribute-work) to a trusted worker.                                                                                          |
| `frontier release DIR [--delay-ms N]`                                | [Return an abandoned claim](../frontier.md#release-an-abandoned-claim) from stdin to the queue.                                                                    |
| `frontier requeue DIR [--limit N]`                                   | [Retry transient failures](../frontier.md#retry-failed-visits) without losing earlier work                                                                         |
| `frontier changes DIR [--after SEQ]`                                 | [Sync updated results](../frontier.md#sync-results-while-workers-continue) in commit order                                                                         |
| `batch extract --schema FILE`, `--baseline FILE` or `--memory FILE`  | [Check typed rows](#check-multiple-fields-on-each-page) across HTML strings on standard input                                                                      |
| `batch jsonld [--type NAME]`                                         | [Read embedded JSON-LD](../jsonld.md#read-several-saved-pages) from a stream of saved pages and keep each page's items and issues                                  |
| `frontier status DIR`, `frontier export DIR`                         | Print queue counts as JSON or stream one JSON record per completed URL.                                                                                            |
| `discover INPUT`                                                     | [Find records](../discover.md) and inspect their sources, field evidence and pagination hints                                                                      |
| `learn SNAPSHOT SNAPSHOT ... --approve`                              | [Combine two to eight reviewed version 2 snapshots](../memory.md). Use `--output FILE` to save the memory file.                                                    |
| `extract INPUT --memory FILE`                                        | Check the latest approved layout. Add `--recover-at 75` to allow supported replacements.                                                                           |
| `collection INPUT [--text] [--filter-controls] [--large-file]`       | [Read a list or directory](../collections.md) with headings and linked text.                                                                                       |
| `article INPUT [--text] [--resolve-streams] [--large-file]`          | [Read the main story](../articles.md) with metadata in JSON or print the body as plain text                                                                        |
| `jsonld INPUT [--type NAME]`                                         | [Read inline JSON-LD](../jsonld.md), including script numbers, JSON pointers and parse issues                                                                      |
| `inspect FILE --output REPORT.html`                                  | [Inspect a saved page](../inspect.md) with optional `--schema FILE` or `--baseline FILE [--recover-at N]`                                                          |
| `worker`                                                             | Run the native JSON Lines protocol for [persistent pipeline workers](../pipeline.md). Use the scheduler to manage worker lifetimes.                                |
| `catalog URL`                                                        | Collect variants from a [public storefront](../../examples/storefront/README.md)                                                                                   |
| `refresh URL --cache FILE`                                           | [Check a saved representation](../refresh.md). Add `--output FILE` to save HTML even if the server returns a 304.                                                  |
| `request PLAN.json`                                                  | [Send an HTTP request](../request.md) and inspect its status, headers and UTF-8 body                                                                               |
| `browser PLAN.json`                                                  | [Interact with a JavaScript application](../browser.md) in Chromium                                                                                                |
| `run PLAN.json`                                                      | [Schedule several seeds](../jobs.md), filter rows and stream verified data                                                                                         |
| `seeds FILE --from sitemap`                                          | Add `--alternates` to include sitemap language links. Import feeds and CSV with `--from feed` or `--from csv`. See [seed imports](../../examples/import/README.md) |
| `seeds FILE --from feed [--base-url URL]`                            | Resolve relative RSS and Atom links using the saved feed’s original URL and inherited `xml:base`. Runs offline.                                                    |
| `query INPUT --query PLAN.json`                                      | [Chain selectors and projections](../query.md)                                                                                                                     |
| `xpath INPUT --xpath EXPRESSION [--xml]`                             | Return a JSON scalar or node values with [lxml](../xpath.md)                                                                                                       |
| `shell INPUT`                                                        | Try CSS, XPath or JSON queries interactively                                                                                                                       |
| `prose INPUT [--include-title] [--markdown] [--large-file]`          | [Read a story body](../query.md#read-the-body-of-a-story) as text or Markdown. Add `--output FILE` to save it.                                                     |
| `batch article [--resolve-streams] [--large-file]`                   | [Read a story from each HTML string](../articles.md#recover-a-story-split-across-saved-html). Add `--resolve-streams` to retry an empty body from saved fragments. |
| `batch prose [--include-title] [--markdown] [--large-file]`          | [Read stories from JSON strings](../query.md#process-multiple-stories) on standard input                                                                           |
| `markdown INPUT [--main \| --focus] [--large-file]`                  | [Choose a Markdown reader](#choose-a-markdown-reader). Add `--output FILE` to save the result.                                                                     |
| `batch markdown [--main \| --focus] [--large-file]`                  | [Convert HTML strings to Markdown](#process-saved-pages-in-a-batch) using the same mode for each page.                                                             |
| `fetch URL`                                                          | Decoded page HTML, with optional rendering                                                                                                                         |
| `extract INPUT`                                                      | Rows selected by one of `--css`, `--xpath`, `--schema` or `--baseline`                                                                                             |
| `record INPUT --schema FILE`                                         | A verified snapshot containing HTML, schema, fingerprints and expected values                                                                                      |
| `replay SNAPSHOT`                                                    | Extract the saved HTML offline. Use `--schema FILE` to try a new schema without the prior fingerprints                                                             |
| `test SNAPSHOT`                                                      | Compare a fresh extraction of the saved page with its expected rows. `--against FILE` substitutes a local HTML file                                                |
| `diff BEFORE AFTER`                                                  | Compare the schemas and expected rows of two snapshots without fetching or executing anything                                                                      |
| `export DIR`                                                         | [Read a journal offline](../offline.md) as JSON Lines. Choose `--schema FILE`, `--css CSS`, `--xpath PATH`, `--articles`, `--collections`, or `--discover`.        |
| `audit DIR --schema FILE`                                            | [Check page and field coverage](../audit.md) before exporting. Add `--min-coverage N` to set the minimum percentage of covered pages.                              |
| `crawl URL`                                                          | Visit pages in breadth-first order. Choose `--schema FILE`, `--css CSS`, `--xpath PATH`, `--articles`, `--collections`, or `--discover`.                           |
| `mcp [--origin URL]`                                                 | Serve [offline tools](guide.md#connect-an-mcp-client) or [enable GET requests on one origin](../webmcp.md)                                                         |

For saved HTML with duplicate attributes or omitted closing tags, [try `--repair-html`](../query.md#repair-common-html-omissions-in-saved-pages) on a query, a direct selector or a CSS or XPath batch.

Add `--values` to `extract --css` or `extract --xpath` to get a JSON array of strings in document order, including duplicates. For example, `./spider extract examples/original.html --css h1 --values` prints `["Field Notes"]`. An empty result prints `[]` and exits with code 1. Omit `--format` when using `--values`.

A direct selector returns one row per match by default. The field is `value`. Add `--attr NAME` to read an attribute and skip elements without it. A schema expects one match per field in a row. `--baseline SNAPSHOT` uses the saved schema and fingerprints to check current HTML. The saved and current sets of keys must agree.

Use [`article --resolve-streams`](../articles.md#recover-a-story-split-across-saved-html) with saved HTML only. It cannot use a URL or renderer. The equivalent Blood call is `spider.stream_article(html)?`.

Only `prose` and `batch prose` accept [`--include-title`](../query.md#include-the-story-heading). The flag prepends a unique visible story `h1` to a nonempty body, as a line of text or a level-one Markdown heading. Spider skips the prefix if no heading qualifies or the body already has 20,000 blocks. The prefix counts toward the 4 MiB output limit. Repeating the flag exits with code 2.

Use `prose --markdown` to [keep table rows](../query.md#keep-a-table-in-a-story) and [preserve links between story paragraphs](../query.md#keep-links-between-paragraphs). Use a CSS selector if you need a particular column as data.

### Choose a Markdown reader

| If you need                                                                           | Run                                                    |
| ------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| The full page, including menus and image alt text                                     | `./spider markdown examples/harbor-guide.html`         |
| The [main region](../query.md#keep-the-main-content) with headings, tables, and links | `./spider markdown examples/harbor-guide.html --main`  |
| Text from a page that mixes useful sections with unrelated links                      | `./spider markdown examples/harbor-guide.html --focus` |
| The [body of a story](../query.md#read-the-body-of-a-story)                           | `./spider prose examples/harbor-guide.html --markdown` |

The experimental `--focus` reader scores each visible text run using its position, surrounding HTML, and nearby links. A run is a stretch of text between tags. The executable includes a layout model trained offline. Processing a saved page requires no model download, external service, or extra dependencies.

After selecting a long paragraph, Spider can keep up to three following paragraphs in the same container. It can also omit long lists of buttons that submit a single form field when other prose remains. If you need the available choices, select the buttons directly and check their `value` attributes.

When a main region contains an explicitly marked story body followed by a comments section, `--focus` can omit a list of three or more marked replies. The reader must keep substantial text from at least two paragraphs in the story. It can still include an author biography. If replies or answers matter, compare the result with plain `markdown` or [select the replies directly](../../examples/README.md#separate-an-announcement-from-replies).

The model skips image-only content, including alt text. It can also drop words inside a link or an emphasis tag. Compare the result with full Markdown if a link label, table cell, or part of a sentence is missing. For required fields, use a selector and check the returned value.

Spider falls back to `--main` if it finds fewer than five visible text runs or the model selects no text beyond spaces and ASCII punctuation. It also falls back if the page exceeds the model's limits on nesting depth, elements, or text runs. The usual [page limits](#limits) still apply. You can pass `--focus` or `--main` to either Markdown command. Combining them is an error.

### Process saved pages in a batch

Run `./spider batch markdown --focus` to apply the experimental reader to each page. Switch to `./spider batch markdown --main` to filter by page region.

Use `./spider batch collection --filter-controls` to omit likely menus and filters on every page. Use [`./spider batch prose`](../query.md#process-multiple-stories) to receive the article body in `text`, or add `--markdown` to receive it in `markdown`. With `--include-title`, the heading appears in the same string as the body.

For `batch article`, `batch collection`, `batch jsonld`, `batch markdown` and `batch prose`, send one JSON string per line on standard input. The command treats every string as HTML, so a filename or URL is literal text. It reads no files and makes no requests.

```sh
python3 -c 'import json, pathlib, sys
for name in sys.argv[1:]:
    print(json.dumps(pathlib.Path(name).read_text(encoding="utf-8"), ensure_ascii=False))' \
  examples/article.html examples/original.html | ./spider batch markdown
```

Each complete line produces one JSON object in order. The `article` and `collection` keys hold the same objects as the corresponding single-page commands. The `markdown` key holds a string. Check `ok` before importing. An empty body keeps the payload and sets `ok` to `false`. If Spider cannot decode or process a record, it returns `ok: false` with an `error` and continues with the next line.

Use [`batch jsonld --type Offer`](../jsonld.md#read-several-saved-pages) to look for nested offers on every page. Omit `--type` for root objects and graph members. The `jsonld` key holds `scripts`, `items`, and `issues`. A page with no matches or any script issues has `ok: false` and retains the report.

The default limit is 2 MiB of HTML per page. For `batch article`, `batch collection`, `batch markdown` and `batch prose`, append `--large-file` to accept larger pages. A JSON string must still fit in 4 MiB including quotes and escapes, excluding the required LF or CRLF. For example, a 3 MiB page with many quotation marks might fit as a file but exceed the limit after encoding. Read that file with `./spider markdown page.html --main --large-file`.

Check both the reply and the final status. The process exits with code 1 if any record has `ok: false`. An oversized line, a missing final newline or an I/O error stops the stream with code 2. Earlier lines can already have reached stdout.

### Check multiple fields on each page

Use `batch extract --schema FILE` to compile a [contract](#extraction-contracts) once. To detect a moved field or a changed label, use `--baseline SNAPSHOT` instead. A schema alone can’t tell when a valid number now represents a different price.

Run this example from the repository root. It records a trusted product page and checks two later layouts in one process.

```sh
dir=$(mktemp -d)
./spider record examples/original.html --schema examples/product.json \
  --output "$dir/product.json"
python3 - <<'PY' | ./spider batch extract --baseline "$dir/product.json" --recover-at 75
from pathlib import Path
import json
for name in ("moved", "changed"):
    print(json.dumps(Path(f"examples/{name}.html").read_text(encoding="utf-8")))
PY
```

The first reply has `data.price` of 29 and `status.price` of `recovered`. In the second reply, the price and its witness disagree. Spider returns `null` for the price and `conflict` for its status. The SKU and title stay available. The command exits with code 1 after writing both replies.

- Each JSON string on stdin represents a page. Only the command line can name a local schema, snapshot or [set of approved layouts](../memory.md#check-an-archive-against-the-same-layouts). Each page uses the same original evidence. Frames can’t change the baseline.
- Each reply has `ok` and either a nonempty `rows` array or an `error` string. A row gives the `key`, `ok`, typed `data` and a [status](#field-status) for every field. Only `ok` and `recovered` populate values. An optional `absent` field returns `null` and leaves the row valid.
- A page with no matching rows returns `no_rows`. Invalid or duplicate keys return `invalid_key`. An oversized reply returns `limit`. The compact reply must fit 4 MiB. Invalid frames keep their place in the stream. A framing error, invalid command or unreadable plan stops the process with code 2.
- Recovery requires a baseline or approved layouts and a threshold of 75 to 100. Omit `--recover-at` for strict matching. Use single-page `extract` if you also need fingerprints, witness values or suggestions.

### Reuse one selector across a batch

Run `./spider batch css SELECTOR` or `./spider batch xpath PATH` to compile one selector before Spider reads the first line. These modes use the same selectors as `extract --values`, including attribute projections. They return one `values` array per page. An empty array means the selector matched no values. Invalid selectors stop the command with code 2.

```sh
printf '%s\n' '"<h2>Lake</h2>"' '"<p>None</p>"' | ./spider batch css h2
# {"ok":true,"values":["Lake"]}
# {"ok":true,"values":[]}
```

Use `./spider batch xpath '//a/@href'` to read raw link attributes. To resolve relative paths and filter destinations, use `batch links`.

### Collect links from saved pages

Use `./spider batch links BASE_URL` to resolve links without visiting them. Supply one absolute HTTP or HTTPS page URL as the base for the whole stream.

```sh
printf '%s\n' '"<a href=\"../report\">Read</a>"' | ./spider batch links https://example.org/news/index
# {"ok":true,"links":["https://example.org/report"]}
```

For pages with different base URLs, omit `BASE_URL`. Each line must then be an object with exactly two strings, `url` and `html`. Spider resolves links independently for each line. A missing, duplicate or unexpected field produces `expected_page`. An unusable URL produces `invalid_url`. Encoding and size checks still apply.

```sh
printf '%s\n' '{"url":"https://example.org/docs/","html":"<a href=faq>FAQ</a>"}' | ./spider batch links
# {"ok":true,"links":["https://example.org/docs/faq"]}
```

Spider reads `a[href]` and `area[href]` in document order. It honors the first HTML base, same-origin checks and nofollow directives. It removes fragments and duplicate destinations. An empty list succeeds. At 1,000 distinct links Spider returns a `limit` error for that page to avoid returning a partial list. The command uses the same framing limits as the text modes. It never requests `robots.txt`. Check the site's policy before fetching any URLs.

## Exit codes and output

| Code | Meaning                                                                                                          |
| ---- | ---------------------------------------------------------------------------------------------------------------- |
| `0`  | No checks failed                                                                                                 |
| `1`  | No match, JSON-LD issue, invalid row identity, field needing review, unverified recording or snapshot difference |
| `2`  | Invalid arguments, URL, schema, snapshot, file, resource limit or operational failure                            |

For [automated imports](../agents.md#handle-the-exit-code), check the exit code before decoding stdout. With `extract --baseline`, code `1` can mean a field needs review (JSON rows) or that the rows could not be matched by key (empty stdout and a diagnostic on stderr).

An `inspect` run that finds a field needing review writes the report and exits with `1`. A review result can include useful rows. A failure before serialization may leave a previous output file intact.

`extract`, `replay` and `crawl` accept `--format`. JSON is the default.

| Format     | Output                                                                                                           |
| ---------- | ---------------------------------------------------------------------------------------------------------------- |
| `json`     | Array of rows with `source`, `key`, `ok`, typed `data` and per-field `checks`                                    |
| `jsonl`    | One JSON object per line. Add `--stream` to emit each page during a crawl                                        |
| `csv`      | Quoted columns for source, key, status and fields. Formula-like cells get a protective apostrophe                |
| `xml`      | One `rows` element with a `row` per record. Each `field` carries a name and status. Unverified values stay empty |
| `markdown` | Escaped table with the same columns as CSV                                                                       |

`--format markdown` creates a table. The `markdown` command converts the document itself.

By default, `crawl` and `export` return `url`, `html`, `depth`, and HTTP `status` for each page. With `--format markdown` and no selectors or schema, a crawl skips blank documents, adds the source URL before each page, and separates pages with a horizontal rule. With a schema, pages without matching rows contribute no rows. A missing required field in a matching row fails the check.

`test` and `diff` produce a JSON object with `ok` and `changes`. Changes identify a key, field, reason, and the before and after text. The reasons include `added`, `removed`, `schema`, `structure`, `presence`, `value` and the failed field's status. A schema change can produce a diff even if the values match.

When a valid page no longer matches the row selector, `test --against` and the `spider_compare` MCP tool report every previous key as `removed`. A new recording still requires at least one matching row.

### Read articles, collections, or discovery reports

To use a reader with `crawl` or `export`, choose one option below and omit `--css`, `--xpath`, and `--schema`. Each record includes the page URL in `source`. A crawl returns a JSON array by default. Use `--format jsonl` for JSON Lines or `--stream` to receive lines as the crawl proceeds. Journal exports always write JSON Lines to stdout.

| Option          | Record payload                                  | Page without a match                         |
| --------------- | ----------------------------------------------- | -------------------------------------------- |
| `--articles`    | `article` with body text and metadata           | Skip the page if `article.text` is empty.    |
| `--collections` | `collection` with text, block count, and region | Skip the page if `collection.text` is empty. |
| `--discover`    | `discovery` with items, pagination, and issues  | Emit a report with `items: []`.              |

For articles and collections, the command exits with `1` if every page has empty text. Discovery exits with `1` if no page has items or any report lists an issue.

When `article` or `collection` finds no text on a single page, it returns a JSON object with empty `text` and zero `blocks`. With `--text`, they write no bytes. Both forms exit with `1`. In a [batch](#process-saved-pages-in-a-batch), each empty result keeps its place and has `ok: false`.

Add [`--filter-controls`](../collections.md#omit-menus-and-filters) to `collection`, `batch collection`, `crawl URL --collections`, or `export DIR --collections` to omit likely menus and filters. Compare the text before and after filtering on a sample page.

```sh
./spider collection examples/catalog-controls.html --text
./spider collection examples/catalog-controls.html --text --filter-controls
```

The filtered output keeps the heading and both book titles and drops the "Sort by price" and "Next" links.

## Extraction contracts

The [sample schema](../../examples/product.json) is a JSON object. Unknown and duplicate keys are errors.

| Key      | Meaning                                                                                                                         |
| -------- | ------------------------------------------------------------------------------------------------------------------------------- |
| `rows`   | Optional CSS selector. The whole document is one row when omitted                                                               |
| `key`    | Required field name to use for row identity. Omit for positional keys in a single extraction. Required for multi-row recordings |
| `fields` | Array of 1–64 field definitions. Field names must be unique                                                                     |

| Field option     | Meaning                                                                                       |
| ---------------- | --------------------------------------------------------------------------------------------- |
| `name`           | Output name, 1–80 bytes                                                                       |
| `css` or `xpath` | Supply exactly one query. CSS `:scope` alone and XPath `.` select the current row             |
| `attr`           | Read a trimmed attribute instead of cleaned text                                              |
| `witness`        | Optional independent CSS check in the same row                                                |
| `type`           | `text` by default. Also `integer`, `number`, `boolean`, `url` or `absolute_url` (unreleased)  |
| `required`       | Defaults to `true`. An absent optional field yields `null`. Invalid present values still fail |

Integers fit in a signed 64-bit value. Numbers are finite decimals. Neither permits thousands separators, a leading plus sign, units or exponents. Boolean values must be `true` or `false`. `url` fields accept HTTP(S) without credentials and root-relative paths. Use `checks[].value` when you need original decimal precision. Use `text` for values like account codes.

### Resolve relative links

In the **unreleased build**, use `absolute_url` for an attribute that should become an HTTP(S) URL. For example, extract the detail link on each book card.

```json
{
  "rows": "article.product_pod",
  "fields": [
    { "name": "link", "css": "h3 a", "attr": "href", "type": "absolute_url" }
  ]
}
```

On `https://shop.example/books/page-2`, a link to `item?edition=2#cover` becomes `https://shop.example/books/item?edition=2`. Spider uses the first `<base href>` if present. It keeps the query and removes the fragment. A link may point to a different origin. Extracting a field never visits the destination.

- Select an attribute with `attr`, CSS `::attr(href)` or XPath `/@href`. To keep the original spelling, use `text`. Use `url` to validate an absolute or root-relative URL without resolving it.
- For saved files, batch HTML strings and snapshots, use absolute links or include an absolute `<base href>`. A snapshot omits the page URL even when you run `record` on a URL. A crawl journal retains it for export and audit.
- If the link cannot resolve, the field is invalid. Keys and witnesses use the resolved value. Two links that differ only by a fragment collide as keys.

Try the [bookshop crawl](../agents.md#export-a-paginated-catalog) to see how links change across pages.

### XPath coverage

Use `|` in native [queries](../query.md) to combine element selectors or selectors ending in the same attribute. For unions with different projections, arbitrary axes, scalar functions and XML, use the separate [XPath 1.0 command](../xpath.md).

You can put spaces, tabs, or line breaks between a supported function name and its parentheses. Spider preserves whitespace inside XPath string literals. See [line endings and blank HTML text](../query.md#match-spaces-and-line-breaks) for the effect of `--repair-html` on the input.

XPath fields support element names, `*`, child and descendant steps, attributes, text predicates, `contains`, `starts-with`, one sibling position or `last()` per step in predicate order, and terminal attributes. Use [a grouped position](../query.md#select-one-match-across-several-parents) such as `(.//a/@href)[1]` to get the first matching attribute across the current row. After matching an element, use `/..` to select its parent. Paths can return the current row but cannot go above it. Terminal `/text()` and `//text()` projections work in query plans and the shell. See the [selector guide](../query.md) for exact semantics and CSS projections.

```sh
./spider extract examples/original.html --xpath '//article[@data-sku]/h1'
./spider extract examples/original.html --xpath '//article/@data-sku'
```

### Field status

By default, only `ok` populates a data field. With [automatic recovery](guide.md#accept-a-replacement-automatically), `recovered` also supplies a value. `absent` is acceptable for an optional field. Every other status requires attention.

| Status      | Interpretation                                                               |
| ----------- | ---------------------------------------------------------------------------- |
| `recovered` | Accepted replacement after `--recover-at`. Review `confidence` and `detail`. |
| `candidate` | A possible replacement. Inspect the suggested CSS and value                  |
| `conflict`  | Independent observations disagree. Check `value` and `witness_value`         |
| `ambiguous` | Multiple matches or closely ranked alternatives                              |
| `drift`     | A witness disappeared or the matched element changed structure               |
| `missing`   | No usable match                                                              |
| `invalid`   | The value failed its type or presence check                                  |

## Network and crawl options

A fetch or crawl without a cookie jar stops with `CrawlError.Redirect` before sending the same GET twice in a redirect chain. For example, if `/start` redirects to `/next` and back to `/start`, Spider sends two page requests. A changed query string can lead to another page. A server that would have succeeded on a later visit to the same URL now fails early.

Cookie jars can change the next request to a URL, so those crawls keep the five-hop limit without the early stop. Explicit request plans and [frontier tasks](../frontier.md) have their own redirect handling.

The native HTTP client reuses connections during a crawl of a plain HTTP origin. By default HTTPS, cookie jars and explicit request plans use curl 8.4 or later. For HTTPS crawls without cookies, the [optional worker](../https.md) reuses connections. Their TLS and proxy configuration comes from curl. The native transport connects directly. The user agent is `BloodSpider/0.70.0`. No redirects leave the original origin. The maximum is five hops. The crawler accepts HTML, XHTML and plain text, and rejects partial responses. For pages and robots files it accepts gzip, zlib-wrapped deflate and raw deflate. Both wire and decoded sizes must fit the byte limits. Request plans require an uncompressed body.

| Flag                   | Default | Behavior                                                                                                                                                                                                                         |
| ---------------------- | ------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--timeout-ms N`       | 15000   | 1–120000 per request and per renderer invocation                                                                                                                                                                                 |
| `--retries N`          | 2       | 0–5 retries for transient transport failures and HTTP 408, 429, 500, 502, 503 and 504                                                                                                                                            |
| `--delay-ms N`         | 250     | 0–60000 between request batches                                                                                                                                                                                                  |
| `--https-pool FILE`    | Off     | Trusted worker executable for HTTPS without a cookie jar                                                                                                                                                                         |
| `--cookies FILE`       | Off     | Persistent curl cookie jar. One worker, 1 MiB maximum                                                                                                                                                                            |
| `--renderer FILE`      | Off     | Run a trusted Node.js adapter after fetching or reading HTML                                                                                                                                                                     |
| `--depth N`            | 2       | Crawl only. 0–32, with the seed at depth zero                                                                                                                                                                                    |
| `--rolling-per-worker` | off     | [Give each worker a connection](../rolling.md#give-each-worker-a-connection) for native HTTP. Uses the same limits as `--rolling`. Choose one.                                                                                   |
| `--rolling`            | off     | [Refill HTTP requests or stream HTTPS results](../rolling.md) in discovery order. Requires `--stream`, a window, zero delay and zero retries.                                                                                    |
| `--window N`           | off     | Crawl only. Queue up to 16 HTTP URLs or 64 HTTPS URLs with the matching helper from the same level. Set `N` at least as high as `--jobs`. [Requirements and examples](../https.md#keep-requests-moving-when-some-pages-are-slow) |
| `--jobs N`             | 2       | Crawl only. 1–16 simultaneous requests on the same origin                                                                                                                                                                        |
| `--limit N`            | 50      | Crawl only. 1–1000 page attempts, including prior attempts on resume                                                                                                                                                             |
| `--allow-path PATH`    | All     | [Queue links under a path prefix](../filters.md). Repeat to allow more prefixes.                                                                                                                                                 |
| `--deny-path PATH`     | None    | Exclude this prefix even when it matches an allowed prefix.                                                                                                                                                                      |
| `--drop-query KEY`     | None    | Remove a specific query key before deduplicating discovered links.                                                                                                                                                               |
| `--journal DIR`        | Off     | Use a [private directory](../journal.md) with `--stream`. Keep `--state` unset.                                                                                                                                                  |
| `--keep-going`         | Off     | [Continue after a child request fails](../rolling.md#continue-after-a-child-request-fails) in fixed or rolling windows. The CLI exits with `1` for a partial crawl.                                                              |
| `--stats FILE`         | Off     | Save [request counts and errors](../journal.md#inspect-missing-pages) as JSON.                                                                                                                                                   |
| `--state FILE`         | Off     | Crawl only. Save a checkpoint after each completed batch                                                                                                                                                                         |
| `--paginate`           | Off     | Follow a single [next page](../discover.md#inspect-pagination-and-crawl-pages) per page. Omit `--follow` and keep this flag on resume.                                                                                           |
| `--discover`           | Off     | Emit a [discovery report](../discover.md) for each page during a crawl or journal export, even if the page has no items.                                                                                                         |
| `--follow CSS`         | Links   | Select the elements that supply links. Use the same selector on resume                                                                                                                                                           |
| `--auto-throttle`      | Off     | Adapt the delay to the last batch duration, subject to the configured and robots minimums                                                                                                                                        |
| `--collections`        | Off     | Read short links and headings during a [crawl or journal export](../collections.md#crawl-and-replay-a-directory). Skip pages without collection text.                                                                            |
| `--filter-controls`    | Off     | With `--collections`, [omit likely menus, sorting links, and filters](../collections.md#omit-menus-and-filters) from the text. The crawler still follows links in the original document.                                         |
| `--detail CSS`         | Off     | [Follow a listing and its detail links](../detail.md). Use with `--paginate` and `--schema FILE`. Only detail pages emit rows.                                                                                                   |
| `--articles`           | Off     | Extract [article text and metadata](../articles.md) during a crawl or journal export. Skip pages without body text.                                                                                                              |
| `--stream`             | Off     | Write JSONL to stdout during the crawl. Incompatible with other formats or `--output`                                                                                                                                            |
| `--resume`             | Off     | Crawl only. Replay and continue the specified state file or journal                                                                                                                                                              |

Robots rules support groups, wildcards, end anchors, longest matches and `Crawl-delay`. A robots 404 or 410 allows access. A denial or unavailable policy stops the run. Retries use exponential backoff starting at 500 ms and honor `Retry-After` seconds or an HTTP date. A requested wait over 60 seconds stops the run. Non-retryable client errors, unsupported content and disallowed redirects on child pages can yield fewer pages than the attempt limit.

Use `--follow-attr NAME` with `--follow CSS` to read links from a [custom attribute](../filters.md#follow-a-custom-attribute). The default is `href`. Keep both settings on resume.

### Limits

- Each page is at most 2 MiB by default. The saved article, collection, prose and Markdown readers accept `--large-file`. Extraction permits 100,000 DOM descendants, 1,000 rows and 200,000 total descendant visits across row scopes.
- Selectors are at most 512 bytes. XPath supports up to 32 steps. Each field value is at most 16 KiB and a key at most 512 bytes.
- A schema is at most 128 KiB, a snapshot 16 MiB and a robots response 512 KiB.
- A `crawl` queue holds at most 1,000 distinct visits. The separate `frontier` queue stores visits on disk. The crawler retains up to 32 MiB of decoded HTML. Uncheckpointed streams release each batch before fetching the next. Checkpoints and exports have a 64 MiB size budget each. The result writer accepts at most 100,000 rows.
- MCP tool arguments have a 6 MiB budget. The text returned by a tool is limited to 4 MiB.

## Blood library

The [consumer tests](../../examples/client/client_tests.blood) import the `spider` package. Use the native engine with Blood 0.0.27. The extraction API takes strings and performs no file or network operations.

In the unreleased build, pass the page URL as the last argument to `extract`, `recover`, `select_values` or `extract_memory` when a schema includes relative links. For example, `spider.extract(html, spec, [], "https://shop.example/books/")` resolves `item` to `https://shop.example/books/item`. Pass each page's own URL when you reuse a prepared selector. If you omit the argument, the HTML needs to supply its own base for relative links.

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

| Function                                                           | Use                                                                                                                     |
| ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------- |
| `discover(html)`                                                   | [Inspect records and evidence](../discover.md) without a schema.                                                        |
| `learn_memory(approved)`, `read_memory(text)`                      | Build and validate [layout memory](../memory.md#use-the-blood-api).                                                     |
| `memory_contract(memory)`, `extract_memory(html, memory, minimum)` | Get the current contract and extract rows. Use `0` for strict checks.                                                   |
| `collection(html)`, `doc.collection()`                             | [Read a list](../collections.md) and check which region supplied the text.                                              |
| `article(html)`                                                    | [Read an article](../articles.md). Check for an empty `text` field.                                                     |
| `jsonld(html, type_name)`                                          | [Find inline data](../jsonld.md) and check each issue. Use an empty type name for all objects.                          |
| `open_journal(dir)`, `reader.next_page()`, `reader.stats()`        | [Read committed pages](../offline.md) with only filesystem access. Always defer `JournalReader.close(move reader)`.     |
| `audit_journal(dir, plan)`, `report.passes(minimum)`               | Evaluate a [prepared contract](../prepared.md) on the journal and apply a [coverage threshold](../audit.md).            |
| `crawl_report(url, options)`                                       | Return buffered pages and `CrawlStats`. Use this in place of `crawl` when `keep_going` is true.                         |
| `session.stats()`, `stream.stats()`                                | Read committed request counts after a successful pull. The `Spider.on_crawl` callback receives them before `on_finish`. |
| `parse_prepared(text)`, `prepare(contract)`                        | [Retain compiled selectors](../prepared.md) and reuse them on a new page.                                               |
| `prepare_field(field)`, `doc.select(field)`                        | Compile a direct selector once and use it with a parsed document.                                                       |
| `run_spider(url, options, mut handler)`                            | Use [lifecycle callbacks](../../examples/hooks/README.md) for page editing and early stopping                           |
| `catalog(url)`                                                     | Return a JSON array of public storefront variants                                                                       |
| `Document.parse(html)`                                             | Parse once for repeated `css`, `xpath` and `query` calls                                                                |
| `query_json(html, plan)`                                           | Execute a query plan and return a JSON count and values                                                                 |
| `markdown(html)` or `main_markdown(html)`                          | Convert an HTML document to Markdown                                                                                    |
| `focus_markdown(html)`                                             | Use the [experimental Markdown reader](#choose-a-markdown-reader) on supplied HTML.                                     |
| `sitemap_urls(input, alternates)`                                  | Read sitemap locations and optionally their XHTML language alternatives                                                 |
| `seed_urls(input, kind)`                                           | Read a list of starting URLs from saved content                                                                         |
| `feed_urls(input, base_url)`                                       | Import RSS or Atom links from saved content using the feed’s original URL as the outer base.                            |
| `open_session(url, options)` and `session.next_page()`             | Pull pages with an optional HTTPS worker. Always `defer spider.CrawlSession.close(move session)`                        |
| `open_crawl(url, options)` and `next_page(mut stream)`             | Pull pages in discovery order without an HTTPS worker                                                                   |
| `request(req)`                                                     | [Send an in-memory HTTP request](../requests-api.md). Check `ok()`, then read `document()` or `json()`.                 |
| `refresh(url, options)`                                            | Use [conditional requests](../refresh.md) and return the current HTML with its change status.                           |
| `request_from_file(path)`                                          | Execute a trusted HTTP request plan and return response JSON                                                            |
| `parse_contract(text)`                                             | Validate schema JSON and return a `Contract`                                                                            |
| `validate_contract(contract)`                                      | Check a programmatically constructed schema                                                                             |
| `select_values(html, field)`                                       | Return direct matches in document order                                                                                 |
| `extract(html, contract, baseline)`                                | Return `Vec<Row>`. Pass `[]` for a first extraction, then the previous verified rows for comparison                     |
| `recover(html, contract, baseline, minimum)`                       | Apply [automatic recovery](guide.md#accept-a-replacement-automatically) to a verified baseline.                         |
| `xpath_json(input, expression, xml)`                               | Evaluate XPath 1.0 with Python 3 and lxml. Requires `std.sys.Process`.                                                  |
| `verified(rows)`                                                   | Require a nonempty result and only `ok` or `absent` fields                                                              |
| `export_rows(source, rows, contract, format)`                      | Format records as `.Json`, `.Jsonl`, `.Csv`, `.Xml` or `.Markdown`                                                      |
| `record(html, schema)` and `read_snapshot(text)`                   | Write a version 2 fixture or read a [version 1 or 2 snapshot](../adaptive.md#use-existing-snapshots)                    |
| `compare(before, after)`                                           | Return field and membership changes, matched by key                                                                     |
| `fetch(url, options)` and `crawl(url, options)`                    | Return one `Page` or a `Vec<Page>`. Pass `CrawlOptions {}` for defaults                                                 |

`fetch` and `crawl` need `std.sys.Process`, `std.sys.Clock`, `std.sys.Fs` and `http.Client`. Provide `spider.Network` and `http.Client.Reactor(spider.pool_config())` around the entire crawl as in the [hooks example](../../examples/hooks/src/main.blood). See [CrawlOptions](../../src/netmodel.blood) and [extraction types](../../src/model.blood) for the exact declarations.
