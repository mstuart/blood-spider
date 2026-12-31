# Blood Spider 0.18.0

## Keep short links in lists and directories

Run `spider collection examples/collection.html` to read a saved ferry schedule. Use `--text` for plain text, or keep the JSON output to see the block count and whether Spider found a main region. The [guide](https://github.com/mstuart/blood-spider/blob/v0.18.0/docs/collections.md) covers saved files, batches, crawls and offline exports.

Choose `crawl --collections` to follow links even through pages with no readable text. If you already saved a crawl, use `export DIR --collections` to read it again offline. Use field selectors when you need the URL of each link.

Blood callers can reuse a parsed document with `Document.collection()`. Python, JavaScript, TypeScript and Rust clients support single pages and batches. They check the region, block count and response status before returning a result.

## Compare the readers

On [90 WCXB listings and collections from 88 domains](https://github.com/mstuart/blood-spider/tree/v0.18.0/benchmarks/collections), Spider collection scored 0.7438 mean word F1, Trafilatura 2.4.0 scored 0.6410 and Spider article scored 0.5333. Spider collection kept more reference text. Trafilatura had higher precision and returned text on every page. Both Spider readers rejected one page over 2 MiB. That page counts as zero.

We froze the readers and scoring rules before measuring this group and kept the 72 development pages separate. The release workflow now replays both commands on all 162 directory pages in addition to its article checks.
