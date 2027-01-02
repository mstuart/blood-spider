# Blood Spider for Node.js

The CLI package includes the native executable and the JavaScript client. Use Node.js 20 or later. Run `npx blood-spider --version` from a project that has the package installed. Both `blood-spider` and `spider` start the same CLI.

For the source checkout or a client-only archive, [install Spider separately](https://github.com/mstuart/blood-spider#install-the-cli). Pass `binary` to the JavaScript client or set `SPIDER_BIN` to override the default executable.

```js
import { Spider } from "blood-spider";

const spider = new Spider({ timeoutMs: 30000 });
console.log(await spider.css("<h1>News</h1>", "h1"));
for (const page of await spider.markdownMany(["<p>Hello</p>", ""])) {
  console.log(page.error ?? page.value);
}
```

Use `await spider.markdown(html, { main: true })` to omit likely navigation and other surrounding content. For malformed HTML, try `await spider.css(html, "li", { repairHtml: true })` or `await spider.xpath(html, "//li", { repairHtml: true })`. Repair can change which duplicate attribute wins. The same options work on the corresponding `Many` methods. Empty Markdown retains `value: ""` with `ok: false`. A selector with no matches returns `[]` with `ok: true`.

To omit likely menus, filters and action links, call `await spider.collection(html, { filterControls: true })` or `await spider.collectionMany(pages, { filterControls: true })`. Compare a sample with the default output. Filtering can remove a useful link styled as a button.

Use `css`, `xpath`, `links`, `article`, `collection`, `prose`, or `markdown` on an HTML string. Append `Many` and supply an iterable of strings to share one subprocess across a batch. Check each result's `ok`, `value` and `error`. Extraction is offline. TypeScript declarations are included.

When a single-page call rejects with `SpiderError`, check `error.pageError` for the same reason you would see in a batch, such as `"limit"`. Process failures and invalid replies leave it `undefined`.

For saved pages with different base URLs, call `await spider.archiveLinks(pages)` with objects with exactly two strings, `url` and `html`. Each result contains same-origin links or a page error in input order. Spider resolves links offline.

Run `npm test` from this directory. See the [integration guide](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md) for examples and limits.

To check the TypeScript declarations from this directory, run `npx --package=typescript@5.9.3 tsc --noEmit --strict --exactOptionalPropertyTypes --target ES2022 --module nodenext types.test.ts` in the source checkout.

## Read prose from saved HTML

Call `await spider.prose(html)` for plain text with one newline between blocks. Pass `{ markdown: true }` to retain formatting such as emphasis and links. Use `proseMany(pages, options)` for one batch or `proseSession(options)` for several batches with the same settings.

```js
import { Spider } from "blood-spider";

const html = "<article><p>The ferry leaves the <strong>east pier</strong> every half hour.</p></article>";
const session = new Spider().proseSession({ markdown: true });
try {
  console.log(await session.prose(html));
  console.log(await session.proseMany(["", html]));
} finally {
  await session.close();
}
```

The first call wraps `east pier` in `**`. The batch keeps the empty page as `{ ok: false, value: "" }`. A rejected page has an `error` instead. Await each call before starting the next and close the session to verify the worker's final status.

### Read pages larger than 2 MiB

Check that `spider --help` lists `--large-file` for your batch command. Pass `{ largeFile: true }` to `article`, `collection`, `markdown`, or `prose`, including their `Many` methods. For a session, set it once in `markdownSession` or `proseSession`, as in `spider.proseSession({ markdown: true, largeFile: true })`.

Each JSON-encoded HTML string must still fit in 4 MiB including quotes and escapes. A call can contain at most 1,000 pages and 16 MiB including line endings. The client rejects oversized input before sending any pages.

## Stream live pages

Call `crawlPages` to start one `spider crawl --stream` process. It makes network requests, so only crawl sites you have permission to access. Supply a trusted HTTP or HTTPS URL without credentials. By default, HTTPS requires curl 8.4 or later.

For IPv4, use four decimal numbers without leading zeros, as in `127.0.0.1`. The client rejects shorthand such as `127.1` before starting Spider.

Replace the example URL with a catalog where `a.product` links to product pages.

```js
import { Spider } from "blood-spider";

const spider = new Spider({ timeoutMs: 30000 });
const url = "https://example.org/catalog/";
const pages = spider.crawlPages(url, { follow: "a.product", depth: 1, limit: 25 });
for await (const page of pages) {
  console.log(page.depth, page.status, page.url, page.html.length);
}
```

The async iterator yields the seed at depth 0, followed by accepted product pages at depth 1 in discovery order. Each `CrawlPage` contains the final URL, HTTP status, depth, and decoded HTML. Spider follows same-origin links, checks robots rules, and deduplicates URLs.

You can combine these options with [request scheduling](#schedule-concurrent-requests). The client rejects unknown options before starting Spider.

| Option | Default | Behavior |
| --- | --- | --- |
| `follow` | Links on `a` and `area` elements | Select links with a CSS selector of up to 512 UTF-8 bytes. |
| `depth` | `2` | Set the maximum depth from 0 to 32. Use 0 for the seed alone. |
| `limit` | `50` | Allow 1 to 1,000 page attempts, including the seed. |
| `signal` | None | Pass an `AbortSignal` to stop the crawl, including a pending read. |

Read to the end to check completion. A nonzero exit rejects with `SpiderError`, even after you receive valid pages. A malformed reply or timeout also stops the crawl with `SpiderError`. Each `next()` gets its own `timeoutMs` budget, including the final wait for process exit. Time spent processing a page doesn't count. Node reads one record at a time and limits HTML to 2 MiB per page and diagnostics to 1 MiB per crawl.

Use one consumer per `CrawlStream` and await each `next()` before calling it again. A `break` or exception inside `for await` cancels the remaining crawl and waits for the CLI to stop. If you iterate manually, call `await pages.close()` to stop early. This also ends a pending read. Early cancellation skips the final status check. On Windows, a running HTTPS request can continue in curl until its own deadline.

For all three crawl methods, aborting a signal acts like calling `close()`. Spider discards unread records and a pending or subsequent `next()` returns `done: true` after the worker stops. An already aborted signal starts no process. When consuming the iterator directly, call `signal.throwIfAborted()` after the loop to distinguish cancellation from successful completion.

With `pipeline` from `node:stream/promises`, pass the pipeline's own signal to the crawl. For example, `await pipeline(({ signal }) => spider.crawlArticles(url, { signal }), sink, { signal: controller.signal })` stops the crawl if the controller aborts or the object-mode sink fails. This lets the pipeline report its original error without waiting for the next crawl timeout.

## Stream live articles and collections

Use `crawlArticles` for story text and publisher metadata or `crawlCollections` for listings and short links. Each call starts one live crawl and runs the reader inside Spider. Both accept the [page crawl options](#stream-live-pages) and [request scheduling options](#schedule-concurrent-requests).

Replace the example URLs with sites you have permission to crawl. The first loop follows links with the `story` class. The second reads only the catalog page.

```js
import { Spider } from "blood-spider";

const spider = new Spider({ timeoutMs: 30000 });
const articles = spider.crawlArticles("https://example.org/news/", {
  follow: "a.story", depth: 1, limit: 25,
});
for await (const { source, article } of articles) {
  console.log(source, article.title, article.text);
}

const collections = spider.crawlCollections("https://example.org/catalog/", {
  depth: 0, filterControls: true,
});
for await (const { source, collection } of collections) {
  console.log(source, collection.region, collection.text);
}
```

Each result contains the final same-origin `source` URL and either an `article` or a `collection`. The publisher's `article.canonical` can point elsewhere. Only `crawlCollections` accepts `filterControls`. It defaults to `false`. Enabling it can remove useful links alongside menus and sorting controls.

Spider omits pages without reader text from the stream. These pages still count toward `limit` and can lead to other pages. For example, if the news index contains only navigation, the first result can be a linked story. If the crawl finishes without producing text, Spider exits with code 1 and the iterator throws `SpiderError`.

Each `next()` timeout covers the wait for the next result, which can span several pages. Read to the end to check for late failures. Use `break` or `await articles.close()` to cancel early.

## Schedule concurrent requests

Use a window on a site that permits concurrent requests without a delay. This example uses a local HTTP server with links to several pages. Change the port to match your server.

```js
import { Spider } from "blood-spider";

const pages = new Spider().crawlPages("http://127.0.0.1:8000/", {
  depth: 1, limit: 65, requestTimeoutMs: 5000,
  jobs: 4, window: 16, delayMs: 0, retries: 0, rolling: true,
});
for await (const page of pages) {
  console.log(page.depth, page.status, page.url);
}
```

Spider runs up to four requests at once and starts more as slots open. Pages arrive in discovery order, so a slow first child can delay output. A positive crawl delay in `robots.txt` forces one request at a time. If the iterator throws, treat the pages you received as a partial result.

Omit scheduling options to keep the CLI defaults. Set both `delayMs` and `retries` explicitly to 0 whenever you set `window`.

| Option | Default | Accepted values |
| --- | --- | --- |
| `jobs` | `2` | 1 to 16 concurrent requests |
| `delayMs` | `250` | 0 to 60,000 milliseconds |
| `retries` | `2` | 0 to 5 retries |
| `requestTimeoutMs` | `15000` | 1 to 120,000 milliseconds per request |
| `window` | Off | At least `jobs`, up to 16 for HTTP or 64 for HTTPS |

`requestTimeoutMs` sets the CLI's `--timeout-ms` on page, article and collection crawls. Omit it to leave the flag unset. The separate `timeoutMs` on `new Spider()` limits how long Node waits for each `next()`. Allow time for several requests, delays and retries between results.

With a fixed window, Spider waits for the whole window before yielding its pages. To read pages sooner over HTTP, set either `rolling: true` to share a connection pool or `rollingPerWorker: true` to let each worker reuse its own connection. Both options require a window and default to `false`.

For any HTTPS window, configure the matching [HTTPS helper](https://github.com/mstuart/blood-spider/blob/main/docs/https.md) with `new Spider({ httpsPool: "/absolute/path/to/spider-pool" })`. Choose a trusted executable yourself. It runs with your permissions and receives full URLs. The client uses it only for HTTPS crawls. HTTPS supports [rolling output](https://github.com/mstuart/blood-spider/blob/main/docs/rolling.md) with `rolling: true` and a window from `jobs` through 64.

## Read embedded JSON-LD

These methods require a CLI that lists `batch jsonld` in `spider --help`. Use `jsonld` for one saved HTML string or `jsonldMany` for a batch. Set `type` to include matching objects inside other objects. Omit it for root objects and graph members.

```js
import { Spider } from "blood-spider";

const html = '<script type="application/ld+json">{"offers":{"@type":"Offer","price":9.25}}</script>';
const partial = '<script type="application/ld+json">bad</script>' + html;
for (const page of await new Spider().jsonldMany([html, partial], { type: "Offer" })) {
  if (page.error) console.warn(page.error);
  if (page.value) console.log(page.ok, page.value.items[0].pointer, page.value.issues);
}
```

Both reports contain an offer at `/offers`. The second has `ok: false` and an `invalid_json` issue for script 1. A page without matches also has `ok: false` and retains its report. Check `issues` before importing values. The typed reader uses JavaScript numbers and rejects a batch containing an unsafe integer or a nonfinite number, including nested values.

### Preserve numeric precision

Use `jsonldLines` when a price needs its original decimal places or a numeric identifier exceeds the safe integer range. This example uses the import above.

```js
const exact = '<script type="application/ld+json">{"@type":"Offer","price":9.2500,"sku":12345678901234567890}</script>';
const [line] = await new Spider().jsonldLines([exact], { type: "Offer" });
console.log(line);
```

Each string contains one validated CLI reply without its line ending. Keep the full line to preserve `9.2500` and `12345678901234567890`. Plain `JSON.parse` can round the numbers. Use a lossless parser if you need to work with the values.

The lines stay in input order. Each contains `ok` and either `jsonld` or `error`. Check `jsonld.issues` on partial reports. Invalid replies and an inconsistent process exit status reject the whole call.

## Reuse a JSON-LD worker

When saved articles arrive in batches, choose a type once for the session. The first batch below prints `/story` for a complete report and `invalid_json` for a broken script. The next call prints `/story` again.

```js
import { Spider } from "blood-spider";

const html = '<script type="application/ld+json">{"story":{"@type":"NewsArticle","headline":"Ferry returns"}}</script>';
const partial = '<script type="application/ld+json">bad</script>' + html;
const session = new Spider().jsonldSession({ type: "NewsArticle" });
try {
  for (const page of await session.jsonldMany([html, partial])) {
    if (page.error) console.log(page.error);
    else if (page.ok) console.log(page.value.items[0].pointer);
    else for (const issue of page.value.issues) console.log(issue.reason);
  }
  console.log((await session.jsonld(html)).items[0].pointer);
} finally {
  await session.close();
}
```

Await each call before starting the next. Use `await session.jsonldLines(pages)` on the same worker to preserve numeric tokens. Page rejections leave the worker available. A timeout or invalid reply ends the session. This includes unsafe numbers in typed replies. Await `close()` to check the exit status across all calls.

## Reuse a Markdown worker

Open one worker when saved pages arrive in batches. The first call below produces `# Routes` and a newline. The second returns two results, one with `Bay` and one with empty Markdown.

```js
import { Spider } from "blood-spider";

const session = new Spider().markdownSession({ main: true });
try {
  console.log(await session.markdown("<nav>Menu</nav><main><h1>Routes</h1></main>"));
  console.log(await session.markdownMany(["<p>Bay</p>", "<nav>Menu</nav>"]));
} finally {
  await session.close();
}
```

Call `markdownSession()` without options to include the menu. Close the worker to check its final status.

## Read a mixed layout

Try `{ focus: true }` when a page mixes instructions, tables, and unrelated links. This experimental reader uses a layout model built into Spider and runs offline.

After installing the client and setting `SPIDER_BIN`, run this example as a Node.js ES module from the repository root.

```js
import { readFile } from "node:fs/promises";
import { Spider } from "blood-spider";

const html = await readFile("examples/harbor-guide.html", "utf8");
const spider = new Spider();
console.log(await spider.markdown(html, { main: true }));

const session = spider.markdownSession({ focus: true });
try {
  for (const page of await session.markdownMany([html, ""])) {
    if (page.error) console.log("Rejected", page.error);
    else console.log(page.ok ? page.value : "Empty Markdown");
  }
} finally {
  await session.close();
}
```

Both readers keep the boarding table. Only `main` keeps the "More trips" links. The blank page prints `Empty Markdown`. The model can omit image labels or words within a sentence, so use a selector for required fields.

For one page, call `await spider.markdown(html, { focus: true })`. For one batch, use `await spider.markdownMany(pages, { focus: true })`. Enabling both `main` and `focus` causes a `RangeError` before Spider starts.

## Reuse a link resolver

For several batches of saved pages, open an archive session. The same offline worker resolves each relative link against that page's original URL.

```js
import { Spider } from "blood-spider";

const html = '<a href="next">Next</a>';
const session = new Spider().archiveSession();
try {
  console.log(await session.links(html, "https://example.org/docs/"));
  const pages = [{ url: "https://example.net/news/", html }];
  for (const page of await session.archiveLinks(pages)) {
    console.log(page.error ?? page.value);
  }
} finally {
  await session.close();
}
```

The first call resolves `https://example.org/docs/next` and the second resolves `https://example.net/news/next`. An invalid URL produces a page error in a batch and leaves the worker usable. Send one batch at a time, with at most 1,000 pages and 16 MiB of encoded input per call. Closing the session checks the exit status against all replies.

## Extract typed rows

With `html` set to the contents of `examples/original.html`, run this from the repository root after importing `Spider`.

```js
const rows = await new Spider().extract(html, { schema: "examples/product.json" });
```

Read the price from `rows[0].data.price`. Check the row’s `status` for fields that need review. Use `extractMany` for multiple pages. See [how to detect changes with a baseline](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md#check-typed-rows-against-a-saved-page).

Use `extractLines` to preserve the exact numbers Spider emits. JavaScript rounds some decimal prices and the typed methods reject integers outside the safe range. This example uses the same HTML and schema.

```js
const prices = ["123456789012345.68", "123456789012345.69"];
const pages = prices.map(price => html.replace("29.00", price));
const lines = await new Spider().extractLines(pages, { schema: "examples/product.json" });
for (const line of lines) console.log(line);
```

Each string is one validated JSON reply in input order, without the trailing newline. It contains `ok` and either `rows` or `error`, including pages that need review or have no rows. Keep the strings or use a lossless JSON parser. Ordinary `JSON.parse` converts both example prices to the same number.

The client rejects the entire batch if a reply repeats a name in the same JSON object. For example, `{"price":"drift","price":"ok"}` gives two statuses for one field. The error identifies the page and ends the session if you opened one. Separate rows can use the same field names.

## Check several approved layouts

Follow the [layout guide](https://github.com/mstuart/blood-spider/blob/main/docs/memory.md) to record and approve the two example layouts. Replace `layouts.json` with the path to that trusted memory file. Choose exactly one schema, baseline or memory file per call.

```js
import { readFile } from "node:fs/promises";
import { Spider } from "blood-spider";

const html = await readFile("examples/memory/changed.html", "utf8");
const [page] = await new Spider().extractMany([html], {
  memory: "layouts.json", recoverAt: 88,
});
if (page.value) console.log(page.value.map((row) => row.data.price)); // [14, 19]
```

Use `extract(html, { memory: "layouts.json" })` to review a single page. Without `recoverAt`, the first price stays `null` with status `candidate`. The client rejects any reply marked `recovered` unless you set a threshold. A baseline or memory file accepts an integer threshold from 75 to 100. Extraction leaves the file unchanged.

## Reuse the extractor across batches

Point `SPIDER_BIN` at the CLI itself, or use `exec` in a shell wrapper. When an offline call times out on POSIX, Node.js stops the worker's process group while it still owns the process ID. A helper that leaves the group or keeps a pipe open after the wrapper has been reaped can survive. On Windows only the direct child is stopped.

Use a session when pages arrive in several batches with the same extraction rules. This example uses the product example from the repository root.

```js
import { readFile } from "node:fs/promises";
import { Spider } from "blood-spider";

const spider = new Spider({ timeoutMs: 30000 });
const html = await readFile("examples/original.html", "utf8");
const session = spider.extractSession({ schema: "examples/product.json" });
try {
  const rows = await session.extract(html);
  console.log(rows[0].data.price);
  for (const page of await session.extractMany(["", html])) {
    if (!page.ok) console.warn(page.error ?? page.value);
  }
} finally {
  await session.close();
}
```

Opening a session starts one process with the same options as `extractMany`. Spider reads the schema, baseline or memory once at startup. Use `await session.extractLines(pages)` on the same worker to keep the original numeric tokens. Open a new session to pick up file or threshold changes. Wait for each call before starting another or closing. Overlapping operations reject with `SpiderError`.

Each call accepts up to 1,000 pages, 4 MiB per JSON-encoded page and 16 MiB of framed input in total. Replies are capped at 64 MiB per call and stderr at 64 MiB over the session. `timeoutMs` applies separately to each exchange and to shutdown. An idle session stays open and can keep Node running.

Invalid input, page rejections and rows needing review leave the session usable. A timeout, process failure or invalid reply ends it permanently. No requests are retried. Always await `close()` to release the child and verify its exit status against **all** replies, including earlier rejected or review pages. Shutdown can report errors even after the last request succeeded. Repeated calls return the same shutdown promise.
