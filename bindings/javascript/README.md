# Blood Spider for Node.js

Requires Node.js 20+ and a trusted Spider 0.20 executable. Install the package with `npm install /absolute/path/to/blood-spider/bindings/javascript`. Set `SPIDER_BIN` to the absolute CLI path or put `spider` on PATH.

```js
import { Spider } from "blood-spider";

const spider = new Spider({ timeoutMs: 30000 });
console.log(await spider.css("<h1>News</h1>", "h1"));
for (const page of await spider.markdownMany(["<p>Hello</p>", ""])) {
  console.log(page.error ?? page.value);
}
```

To omit likely menus, filters and action links, call `await spider.collection(html, { filterControls: true })` or `await spider.collectionMany(pages, { filterControls: true })`. Compare a sample with the default output. Filtering can remove a useful link styled as a button.

Use `css`, `xpath`, `links`, `article`, `collection` or `markdown` on an HTML string. Append `Many` and supply an iterable of strings to share one subprocess across a batch. Check each result's `ok`, `value` and `error`. A rejected single page or failed process rejects the promise with `SpiderError`. Extraction is offline. TypeScript declarations are included.

Run `npm test` from this directory. See the [integration guide](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md) for examples and limits.

To check the TypeScript declarations from this directory, run `npx --package=typescript@5.9.3 tsc --noEmit --strict --exactOptionalPropertyTypes --target ES2022 --module nodenext types.test.ts` in the source checkout.

## Extract typed rows

With `html` set to the contents of `examples/original.html`, run this from the repository root after importing `Spider`.

```js
const rows = await new Spider().extract(html, { schema: "examples/product.json" });
```

Read the price from `rows[0].data.price`. Check the row’s `status` for fields that need review. Use `extractMany` for multiple pages. See [how to detect changes with a baseline](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md#check-typed-rows-against-a-saved-page).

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

Use `extract(html, { memory: "layouts.json" })` to review a single page. Without `recoverAt`, the first price stays `null` with status `candidate`. A baseline or memory file accepts an integer threshold from 75 to 100. Extraction leaves the file unchanged.
