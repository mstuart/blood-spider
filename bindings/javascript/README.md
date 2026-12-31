# Blood Spider for Node.js

Requires Node.js 20+ and a trusted Spider 0.12 executable. Install the package with `npm install /absolute/path/to/blood-spider/bindings/javascript`. Set `SPIDER_BIN` to the absolute CLI path or put `spider` on PATH.

```js
import { Spider } from "blood-spider";

const spider = new Spider({ timeoutMs: 30000 });
console.log(await spider.css("<h1>News</h1>", "h1"));
for (const page of await spider.markdownMany(["<p>Hello</p>", ""])) {
  console.log(page.error ?? page.value);
}
```

Use `css`, `xpath`, `links`, `article` or `markdown` on an HTML string. Append `Many` and supply an iterable of strings to share one subprocess across a batch. Check each result's `ok`, `value` and `error`. A rejected single page or failed process rejects the promise with `SpiderError`. Extraction is offline. TypeScript declarations are included.

Run `npm test` from this directory. See the [integration guide](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md) for examples and limits.
