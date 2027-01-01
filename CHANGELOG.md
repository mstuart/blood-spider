# Blood Spider 0.60.0

## Keep a changed label out of a recovered price

When all saved selectors disappear, an earlier label can now block a conflicting match based on an identity marker. With `--recover-at 75`, Spider kept 18 of 20 valid fields and accepted none of nine wrong fields in [29 targeted checks](https://github.com/mstuart/blood-spider/tree/v0.60.0/benchmarks/memory_labels). It previously accepted three wrong fields. The two product name changes still need review.

## Choose a transfer mode for large responses

On trusted Linux hosts, `SPIDER_POOL_MEMFD=2` lets rolling HTTPS crawls use a shared file for groups of 2 through 16 pages. The default remains the pipe. Review the [privacy implications](https://github.com/mstuart/blood-spider/blob/v0.60.0/docs/https.md#transfer-large-responses-on-linux) first.

With a window of four, paired throughput improved by 1.81× on 1.8 MiB pages in [local HTTPS tests](https://github.com/mstuart/blood-spider/tree/v0.60.0/benchmarks/rolling_store). With a window of 16 the shared file used more memory, and 8 KiB pages lost throughput.

## Read column groups and deeply nested prose

Use `--repair-html` for tables with missing column group end tags. CSS and XPath each matched [25 expected answers](https://github.com/mstuart/blood-spider/tree/v0.60.0/benchmarks/optional_markup#separate-column-groups), up from nine. Default results stayed the same.

The prose reader now handles a deep chain of unrecognized inline elements. One page changed on [5,593 development pages](https://github.com/mstuart/blood-spider/tree/v0.60.0/benchmarks/prose_regions). It recovered all 4,195 reference words. Another 294 pages still returned no prose.
