# Blood Spider 0.3.0

Spider can reuse HTTPS connections, stream larger crawls and detect more cases where a selector still matches the wrong field.

## What changed

- Use [`--https-pool ./spider-pool`](https://github.com/mstuart/blood-spider/blob/v0.3.0/docs/https.md) on Linux and macOS for HTTPS without cookies. The release archives include a libcurl helper. The default transport and Windows builds continue to use curl for HTTPS.
- Crawl gzip and zlib-wrapped deflate responses. Spider checks the size limits on both compressed and decoded bytes, including robots files.
- Stream a collection larger than 32 MiB with `--stream` and no state file. The crawler releases completed batches. Buffered crawls and checkpoints keep the 32 MiB HTML limit.
- Check stable attributes, container markers and short adjacent labels against a saved page. A style match alone can no longer authorize automatic recovery. See [adaptive matching](https://github.com/mstuart/blood-spider/blob/v0.3.0/docs/adaptive.md) for the new checks.

## Upgrading

Verify the chosen archive against `SHA256SUMS.txt`. For Homebrew, follow the [formula instructions](https://github.com/mstuart/blood-spider/blob/v0.3.0/docs/homebrew.md). Linux and macOS users need libcurl 7.88 or later with TLS support only for the optional worker.

The CLI reads version 1 and 2 snapshots. New recordings use version 2, which older readers cannot open. Keep your original fixtures during the upgrade. Blood clients using the helper should use `open_session` and defer `CrawlSession.close`. Existing callers of `open_crawl` can continue without a helper.

## Measurements

The [sequential HTTPS comparison](https://github.com/mstuart/blood-spider/tree/v0.3.0/benchmarks/real_spider) checks every request and all 720 titles. The median was 31 ms with pooling, 516 ms with the 0.3 default and 432 ms with 0.2. These are local measurements including startup.

The [extraction suites](https://github.com/mstuart/blood-spider/tree/v0.3.0/benchmarks#extraction-accuracy) count missed answers alongside wrong ones. On 16 held-out schedule pages, Spider 0.3 returned four correct times and withheld twelve. Version 0.2 returned six correct times, three wrong times and seven empty results. Review coverage on your own pages before enabling automatic recovery.

[Previous release](https://github.com/mstuart/blood-spider/releases/tag/v0.2.0)
