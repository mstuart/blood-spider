# Blood Spider 0.37.0

## Recover content on unusual page layouts

Try [`spider markdown INPUT --main`](https://github.com/mstuart/blood-spider/blob/v0.37.0/docs/query.md#keep-the-main-content) on a deeply nested article, a course page or a standalone forum thread. The reader can keep the introduction while removing menu links and follow-up stories. Compare the full conversion before using the filter on a directory.

[Review the two development runs](https://github.com/mstuart/blood-spider/blob/v0.37.0/benchmarks/regions/LAYOUTS.md) on the same 5,593 pages. The report separates changes in text coverage from the first comparison on unfamiliar sites.

## Read pages as they arrive

[Open a Markdown session](https://github.com/mstuart/blood-spider/blob/v0.37.0/docs/integrations.md#reuse-a-markdown-worker) in Python, Node.js or Rust. Send a page or a small batch to the same process. Check each result and close the worker when the stream ends.

## Keep collecting when a page repeats every item

Set [`pageMarker`](https://github.com/mstuart/blood-spider/blob/v0.37.0/docs/browser.md#continue-past-a-page-of-duplicates) to the current page indicator for a list that updates in place. A changed marker lets Spider reach the next page even when all the rows repeat. Pick a marker that changes after the list finishes loading.

If the browser stops early, [look for the page and action number](https://github.com/mstuart/blood-spider/blob/v0.37.0/docs/browser.md#locate-a-failed-action) on stderr. Native CSS now also [matches optional buttons](https://github.com/mstuart/blood-spider/blob/v0.37.0/docs/query.md#match-optional-buttons).

## Check the price source

When an offer has no direct price, [discovery can read one eligible price specification](https://github.com/mstuart/blood-spider/blob/v0.37.0/docs/discover.md#check-a-price-before-you-import-it). Review the evidence path before importing a price. A product with multiple microdata offers no longer combines an amount and a currency from different offers.

## Recover a lost completion reply

Upgrade the [pipeline coordinator and workers](https://github.com/mstuart/blood-spider/blob/v0.37.0/docs/pipeline.md#connect-another-host) together. A worker can resend a completion after losing the reply. The coordinator recognizes a matching receipt and acknowledges it without saving the observations twice. A new lease can still repeat a fetch.
