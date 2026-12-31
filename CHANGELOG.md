# Blood Spider 0.34.0

## Retry a worker reply after a lost acknowledgment

Save the worker's reply in a private file and run `spider frontier complete DIR --idempotent < reply.json`. If the connection drops, send the same bytes again with the same option. The coordinator can acknowledge an earlier commit without repeating link discovery or adding duplicate changes. Requeuing a completed visit invalidates its batch receipt.

Use the option on the first submission. [Read how to handle lost replies](https://github.com/mstuart/blood-spider/blob/v0.34.0/docs/frontier.md#retry-a-completion-after-a-lost-acknowledgment) before enabling retries.

## Keep distinct prices separate

A queue can round two large decimal prices to the same number. Both [pipeline worker modes](https://github.com/mstuart/blood-spider/blob/v0.34.0/docs/pipeline.md#preserve-exact-prices) now reject a seed if storing a decimal would change its value. Use a text field for prices that need every digit. Earlier queues cannot reconstruct lost digits. Recrawl affected records into a new queue. Discard a partial export if the command exits with code 2.

## Resolve each saved page's links against its own URL

Use `archive_links` in Python or Rust and `archiveLinks` in Node.js to pass a URL with each HTML document. All three clients run one offline process per batch. The [archive example](https://github.com/mstuart/blood-spider/blob/v0.34.0/docs/integrations.md#resolve-links-from-different-page-urls) shows how the same relative link can lead to different sites.

## Wait for the right API response

A preview and a selected product can use the same path. Add a [query filter](https://github.com/mstuart/blood-spider/blob/v0.34.0/docs/browser.md#distinguish-requests-to-the-same-path) to the capture rule to wait for the selected product. Each specified parameter must occur exactly once. Plans without the filter keep matching by path.

## Refresh cached pages with new validators

When a server returns 304 with a new ETag for a date-only cache entry, Spider fetches the full page before saving that tag. It also checks the full response before replacing a weak ETag with a strong one. This can add one request. A failed follow-up leaves the previous [cache and HTML](https://github.com/mstuart/blood-spider/blob/v0.34.0/docs/refresh.md) in place.

## Use an installed CLI with the Node adapters

Set `SPIDER_BIN` to the absolute path of a trusted executable before starting the browser renderer or MCP bridge outside the checkout. Paths can include spaces. The adapters still require the matching Node source and dependencies. Without the variable, they use the CLI in the checkout.

## Choose an HTTP schedule

[Compare 128 local crawls](https://github.com/mstuart/blood-spider/blob/v0.34.0/benchmarks/scheduling/RESULTS.md) with four jobs and a window of 16. Rolling delivered the first child earlier in both delayed tests. It finished sooner in all eight pairs with four slow pages and used more CPU on all four workloads.
