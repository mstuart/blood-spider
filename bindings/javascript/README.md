# Blood Spider for Node.js

Requires Node.js 20+ and a trusted Spider 0.34 executable. Install the package with `npm install /absolute/path/to/blood-spider/bindings/javascript`. Set `SPIDER_BIN` to the absolute CLI path or put `spider` on PATH.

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

Use `css`, `xpath`, `links`, `article`, `collection` or `markdown` on an HTML string. Append `Many` and supply an iterable of strings to share one subprocess across a batch. Check each result's `ok`, `value` and `error`. A rejected single page or failed process rejects the promise with `SpiderError`. Extraction is offline. TypeScript declarations are included.

For saved pages with different base URLs, call `await spider.archiveLinks(pages)` with objects with exactly two strings, `url` and `html`. Each result contains same-origin links or a page error in input order. Spider resolves links offline.

Run `npm test` from this directory. See the [integration guide](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md) for examples and limits.

To check the TypeScript declarations from this directory, run `npx --package=typescript@5.9.3 tsc --noEmit --strict --exactOptionalPropertyTypes --target ES2022 --module nodenext types.test.ts` in the source checkout.

## Extract typed rows

With `html` set to the contents of `examples/original.html`, run this from the repository root after importing `Spider`.

```js
const rows = await new Spider().extract(html, { schema: "examples/product.json" });
```

Read the price from `rows[0].data.price`. Check the row’s `status` for fields that need review. Use `extractMany` for multiple pages. See [how to detect changes with a baseline](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md#check-typed-rows-against-a-saved-page).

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

Opening a session starts one process with the same options as `extractMany`. Spider reads the schema, baseline or memory once at startup. Open a new session to pick up file or threshold changes. Wait for each call before starting another or closing. Overlapping operations reject with `SpiderError`.

Each call accepts up to 1,000 pages, 4 MiB per JSON-encoded page and 16 MiB of framed input in total. Replies are capped at 64 MiB per call and stderr at 64 MiB over the session. `timeoutMs` applies separately to each exchange and to shutdown. An idle session stays open and can keep Node running.

Invalid input, page rejections and rows needing review leave the session usable. A timeout, process failure or invalid reply ends it permanently. No requests are retried. Always await `close()` to release the child and verify its exit status against **all** replies, including earlier rejected or review pages. Shutdown can report errors even after the last request succeeded. Repeated calls return the same shutdown promise.
