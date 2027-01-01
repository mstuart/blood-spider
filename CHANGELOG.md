# Blood Spider 0.41.0

## Review a table when its columns move

If you approved a table with headings and then a layout without them, older versions could silently return an order count as stock after a column swap. [Approved memory](https://github.com/mstuart/blood-spider/blob/v0.41.0/docs/memory.md#how-spider-resolves-disagreements) now checks saved headings even when the selector still matches. Spider withholds a field if it can no longer confirm its heading.

On [24 column orders](https://github.com/mstuart/blood-spider/blob/v0.41.0/benchmarks/memory_columns.md), Spider kept 72 valid updates and flagged all 216 moved values. A custom lookup by unique heading recovered all 288 values. If you need automatic recovery with one saved layout, see [how to follow a table column](https://github.com/mstuart/blood-spider/blob/v0.41.0/docs/adaptive.md#follow-a-table-column).

## Stream pages and extracted records

Choose the job count, delay, retry limit and window from [Python, Node.js or Rust](https://github.com/mstuart/blood-spider/blob/v0.41.0/docs/integrations.md#schedule-concurrent-requests). The default settings stay the same. Use a rolling window only where the site permits concurrent requests without a delay.

The [rolling CLI](https://github.com/mstuart/blood-spider/blob/v0.41.0/docs/rolling.md#options-and-failures) also streams article, collection and discovery results. Check the exit code after the last row. A late request can still fail.

For a [persistent queue](https://github.com/mstuart/blood-spider/blob/v0.41.0/docs/frontier.md#control-the-workload), a local worker can keep its HTTPS connections across consecutive batches on one origin. It closes the helper on a failed visit, an origin change or exit. On [1,024 local HTTPS pages](https://github.com/mstuart/blood-spider/blob/v0.41.0/benchmarks/frontier_https/), the worker finished 2.85× faster with four jobs and 3.41× faster with sixteen jobs in the median pair.

## Select a parent and check an offer

Use [`article:has(> ul > li.tag)`](https://github.com/mstuart/blood-spider/blob/v0.41.0/docs/query.md#select-a-parent-with-a-specific-child-path) to match an article with a tagged item in a direct child list. The selector can also follow adjacent and later siblings.

When an Offer supplies an unambiguous [currency in a sibling `meta` element](https://github.com/mstuart/blood-spider/blob/v0.41.0/docs/adaptive.md#check-a-price-when-the-sku-stays-the-same), Spider can now withhold a price if its currency changes or disappears. The product key, amount and selector can all stay the same.

## Replace a completed export

Use [`--output FILE`](https://github.com/mstuart/blood-spider/blob/v0.41.0/docs/pipeline.md#replace-an-export-file-safely) with `python3 -m pipeline export` or `conflicts`. A reader opening the file sees the previous snapshot until the new file replaces it. Omit the option to stream JSON Lines to stdout.

## Read stories in older layouts

The prose readers separate a story from navigation in nested tables. On [1,171 older news pages](https://github.com/mstuart/blood-spider/blob/v0.41.0/benchmarks/daniel/LAYOUTS.md), both modes improved word F1 on 39 pages and tied on the rest. They also omitted some opening text. Use `article` if you need a headline, and check the first paragraph on a sample of your pages.

On [625 Russian news pages](https://github.com/mstuart/blood-spider/blob/v0.41.0/benchmarks/ispras/RESULTS.md), 0.41 matched all 0.39 prose results. Trafilatura had the higher average word F1 on those sites. The paired 95% interval included a tie.
