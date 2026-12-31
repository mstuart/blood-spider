# Blood Spider 0.24.0

## Keep links and form values accurate

Spider now preserves query parameters such as `&region=US` when reading URLs from HTML attributes. The [attribute comparison](https://github.com/mstuart/blood-spider/tree/v0.24.0/benchmarks/attributes) matched lxml on all 3,195 values for both CSS and XPath. Generated CSS paths selected only the original element in 39 of 39 cases, up from 28 of 39.

If a field changes from an adult fare to a child fare, [saved layouts](https://github.com/mstuart/blood-spider/blob/v0.24.0/docs/adaptive.md#check-a-form-field-against-its-label) now check the associated `label for` even if the input ID stays the same. You can keep your existing snapshots.

## Read lists that reuse the same rows

Use `scrollBy` to [collect a list](https://github.com/mstuart/blood-spider/blob/v0.24.0/docs/browser.md#collect-a-changing-list) in smaller steps. Add `scrollContainer` when the list has its own scrollbar. If values arrive later than row IDs, wait for a readiness marker before collecting them.

## Preserve document structure

The [document readers](https://github.com/mstuart/blood-spider/blob/v0.24.0/docs/documents.md) keep table positions across blank cells, read PowerPoint chart data, infer omitted spreadsheet addresses and resolve namespaced XML attributes. PDF pages with form fields now carry a review warning.

## Use the Linux transfer store with a smaller window

With `SPIDER_POOL_MEMFD=1`, Spider can now read large responses from the memory-backed file when the window size equals the number of jobs. A [loopback comparison](https://github.com/mstuart/blood-spider/tree/v0.24.0/benchmarks/poolstore) measured 336 ms for the prototype and 541 ms for 0.22 with four jobs and a four-page window. Memory use at that window size barely changed. The option remains off by default.
