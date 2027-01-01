# Blood Spider 0.42.0

## Review a table when its columns move

If you approved a table with headings and then a layout without them, older versions could silently return an order count as stock after a column swap. [Approved memory](https://github.com/mstuart/blood-spider/blob/v0.42.0/docs/memory.md#how-spider-resolves-disagreements) now checks saved headings even when the selector still matches. Spider withholds a field if it can no longer confirm its heading.

On [24 column orders](https://github.com/mstuart/blood-spider/blob/v0.42.0/benchmarks/memory_columns.md), Spider kept 72 valid updates and flagged all 216 moved values. A custom lookup by unique heading recovered all 288 values. If you need automatic recovery with one saved layout, see [how to follow a table column](https://github.com/mstuart/blood-spider/blob/v0.42.0/docs/adaptive.md#follow-a-table-column).

## Save progress during concurrent requests

Combine [a request window and a journal](https://github.com/mstuart/blood-spider/blob/v0.42.0/docs/journal-window.md) to resume an interrupted crawl. Fixed windows commit the entire window before writing its rows. A rolling window commits each visit in discovery order. If a later response stalls, you can keep the earlier visits. Requests beyond the last saved visit can run again.

## Find a containing article or product

Use [`//h1/ancestor::article[1]/@id`](https://github.com/mstuart/blood-spider/blob/v0.42.0/docs/query.md#find-the-nearest-enclosing-element) to find the nearest article around a heading. Use `ancestor-or-self::` when the starting element can hold the value. Spider matched lxml on all 728 [nested listing queries](https://github.com/mstuart/blood-spider/blob/v0.42.0/scripts/xpath_ancestors.py), up from 16 in 0.41.

When one alternative in [`:is()` or `:where()`](https://github.com/mstuart/blood-spider/blob/v0.42.0/docs/query.md#keep-working-alternatives-in-a-selector) is invalid, the others can still match. Spider matched Chromium on all 54 [cases for these lists](https://github.com/mstuart/blood-spider/tree/v0.42.0/benchmarks/css_selectors/#alternatives-in-is-and-where), up from six.

## Capture several replies and read grouped chart labels

If one click loads three batches, set [`minResponses` to 3](https://github.com/mstuart/blood-spider/blob/v0.42.0/docs/browser.md#wait-for-several-responses-from-one-interaction) in a single `waitApi` action. All three replies share the same deadline.

Use [`category_level`](https://github.com/mstuart/blood-spider/blob/v0.42.0/docs/documents.md) to distinguish individual labels from their parent groups in a PowerPoint chart. Read the cached categories and values together by series and point.

## Check story openings on older pages

Both prose modes recovered ten previously empty [Russian articles](https://github.com/mstuart/blood-spider/blob/v0.42.0/benchmarks/ispras/RESULTS.md#compare-later-builds) from one site. Two pages still returned no text. Spider led Trafilatura on the average page, while Trafilatura led on the average site.

On [1,171 older stories](https://github.com/mstuart/blood-spider/blob/v0.42.0/benchmarks/daniel/LAYOUTS.md), 16 improved and the rest tied on word F1. Removing navigation also dropped some correct words on one page. All [191 newer articles](https://github.com/mstuart/blood-spider/blob/v0.42.0/benchmarks/publishers/PROSE.md#check-for-regressions-in-042) produced the same results as 0.41.
