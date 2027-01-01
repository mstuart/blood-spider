// Offline CSS reference. Resolve parse5 from Cheerio's own dependency tree.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const { load } = require("cheerio");
const parse5 = createRequire(require.resolve("cheerio")).resolve("parse5");
const manifest = join(dirname(parse5), "../../package.json");
const rows = JSON.parse(readFileSync(0, "utf8"));
const values = rows.map(({ page, css }) => {
  const $ = load(page);
  return $(css).get().map(node => $(node).text());
});
process.stdout.write(JSON.stringify({
  node: process.version,
  cheerio: require("cheerio/package.json").version,
  parse5: JSON.parse(readFileSync(manifest, "utf8")).version,
  values,
}));
