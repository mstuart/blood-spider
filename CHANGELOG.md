# Blood Spider 0.12.0

You can now share a crawl across workers, render a page only when a field is missing and monitor a queue as it runs.

## Try the native queue

```sh
printf '%s\n' 'https://example.org/' 'https://example.org/#again' | spider frontier enqueue pages
spider frontier status pages
```

The queue contains one pending URL. The commands above make no network requests. On a site you can crawl, use `spider frontier work pages --css h1 --adaptive` and `spider frontier export pages`.

- [Persistent queues](https://github.com/mstuart/blood-spider/blob/v0.12.0/docs/frontier.md) store URLs and results in SQLite. Workers lease one origin at a time. An expired lease can be reclaimed. Use an authenticated channel between hosts and a single local coordinator for the database.
- [Browser plans](https://github.com/mstuart/blood-spider/blob/v0.12.0/docs/browser.md) can check a selector over HTTP before launching Chromium. Reuse an isolated browser pool, allow specific asset origins or same-origin frames and capture selected API fields.
- [Document readers](https://github.com/mstuart/blood-spider/blob/v0.12.0/docs/documents.md) add optional Python support for static CSS, XPath 1.0, XML, PDF and Office text, multilingual articles, structured data and schema suggestions.
- [Operations](https://github.com/mstuart/blood-spider/blob/v0.12.0/docs/operations.md) includes a local dashboard, CPU and memory sampling, Prometheus metrics, OpenTelemetry export and Python plugins.
- [Clients and editor integration](https://github.com/mstuart/blood-spider/blob/v0.12.0/docs/integrations.md) let you run the CLI from Python, Node.js, Rust and VS Code.

## Upgrading

Keep existing journals and pipeline databases in their original workflows. Start the new frontier in a fresh private directory. Workers must use the same version. Choose a lease longer than the expected request, retry and delay budget. A repeated request is possible after a worker crashes.

Install the native archive for your platform and verify it against `SHA256SUMS.txt`. The client archives require the native CLI. The optional Python readers, dashboard and browser adapters live in the source checkout.

[Inspect the benchmark protocols and raw samples](https://github.com/mstuart/blood-spider/tree/v0.12.0/benchmarks/field). The million-URL test measures scheduling. The 10,000-page test selects titles from Rust documentation. Neither measures extraction quality on arbitrary sites. Download `reader.json` for the separate check of the packaged Linux executable on 1,333 saved pages.
