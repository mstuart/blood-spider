# Blood Spider 0.33.0

## Wait for the label that belongs to a browser row

A scrolling table can reuse a row for item 102 while it still displays the price for item 101. Add `"matchKeyAttr": "data-id"` to a required field when its child element also identifies the item. Spider waits for exactly one matching element with the row's key and a nonblank value. If the keys never agree, the collection fails at the deadline.

See the [browser plan and live session example](https://github.com/mstuart/blood-spider/blob/v0.33.0/docs/browser.md#match-a-label-to-its-row). Existing plans keep their current behavior.

## Select the last matching sibling

`//section[last()][normalize-space(.)='Total']` now reads text only from the last section under each parent. Earlier siblings no longer exhaust the string budget for this query. Move `[last()]` to the end to check every section first. The [predicate limits](https://github.com/mstuart/blood-spider/blob/v0.33.0/docs/query.md) still apply to text that Spider reads.

## Find a spreadsheet label's range

The [XLSX reader](https://github.com/mstuart/blood-spider/blob/v0.33.0/docs/documents.md) includes `merged_range` on values in merged cells. A heading at B1 spanning two columns can now report `B1:C1`. Check `issues` for stored values outside the top-left cell. Spider leaves blank cells empty.

## Read lessons without the related topics menu

The [main Markdown reader](https://github.com/mstuart/blood-spider/blob/v0.33.0/docs/query.md#keep-the-main-content) recognizes groups of buttons after a lesson and more side-column names. If the links themselves are your material, compare the full conversion before using `--main`.

## Choose a request schedule

[Review 504 local crawls](https://github.com/mstuart/blood-spider/blob/v0.33.0/benchmarks/sustained/COMPARE.md) before switching schedules. We tested an earlier refill for rolling HTTP and left it out of the release. It finished first against the earlier rolling schedule in 35 of 72 pairs. Fixed windows finished faster than the prototype in 64 of 72 pairs.
