import { createInterface } from "node:readline";
import { once } from "node:events";
import { load } from "cheerio";
const stream = createInterface({ input: process.stdin, crlfDelay: Infinity });
for await (const line of stream) {
  const $ = load(JSON.parse(line));
  const values = $("title").toArray().map(el => $(el).text().trim().replace(/\s+/gu, " "));
  if (!process.stdout.write(JSON.stringify({ok: true, values}) + "\n")) {
    await once(process.stdout, "drain");
  }
}
