# Blood Spider 0.44.0

## Cancel a pending crawl from Node.js

Pass an [`AbortSignal`](https://github.com/mstuart/blood-spider/blob/v0.44.0/docs/integrations.md#finish-or-cancel-a-crawl) to `crawlPages`, `crawlArticles` or `crawlCollections`. A cancelled read ends the iterator. Call `signal.throwIfAborted()` after the loop to distinguish cancellation from completion.

## Wait for the current frame

If an [iframe reloads during a list wait](https://github.com/mstuart/blood-spider/blob/v0.44.0/docs/browser.md#authorize-assets-and-frames), Spider restarts the stability timer even when the URL and rows look the same. A history update in the same document preserves the timer.

## Recognize when a window is too large

Use the [matching HTTPS helper](https://github.com/mstuart/blood-spider/blob/v0.44.0/docs/rolling.md#read-https-pages-as-they-arrive) to get `CrawlError.Limit` when queued replies exceed the 32 MiB wire allowance. A lost connection to the helper still reports `CrawlError.Transport`. Check the exit status even if the crawl has already printed rows.

The [loopback comparison](https://github.com/mstuart/blood-spider/tree/v0.44.0/benchmarks/small_rolling) reproduced the limit after 17 and 18 ordered rows in two runs with a window of 64. A window of 16 completed both runs. Reduce the window first, then check that each page fits the 2 MiB limit.

## Recover short reports and quoted passages

Both prose modes improved on two of [625 Russian news pages](https://github.com/mstuart/blood-spider/blob/v0.44.0/benchmarks/ispras/RESULTS.md#what-changed-in-044). Spider kept all 52 matching words on one brief while removing 520 extra words. Recovering text around a quotation gained 121 matches and 28 extra words on the other page.

Results on the remaining 623 pages, [1,171 older stories](https://github.com/mstuart/blood-spider/blob/v0.44.0/benchmarks/daniel/LAYOUTS.md) and [191 newer articles](https://github.com/mstuart/blood-spider/blob/v0.44.0/benchmarks/publishers/PROSE.md#check-for-regressions-in-044) matched 0.43. These are development results. Check both ends of a story before applying the reader to a new layout.
