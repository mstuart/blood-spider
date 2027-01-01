import { Spider } from "blood-spider";

const [reader, url, httpsPool] = process.argv.slice(2);
if (!["articles", "collections"].includes(reader) || !url || !httpsPool) {
  throw new Error("Usage: node crawl_readers.mjs articles|collections HTTPS_URL SPIDER_POOL");
}

const spider = new Spider({ httpsPool, timeoutMs: 30000 });
const options = {
  follow: "a.entry", depth: 1, limit: 18, jobs: 4, window: 17,
  delayMs: 0, retries: 0, rolling: true,
};
const stream = reader === "articles"
  ? spider.crawlArticles(url, options)
  : spider.crawlCollections(url, { ...options, filterControls: true });

// Read through the final status. Earlier rows can survive a late failure.
for await (const record of stream) {
  console.log(JSON.stringify(record));
}
