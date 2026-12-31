# Blood Spider 0.39.0

## Read listing pages and save details

Use [`crawl --paginate --detail 'a.book' --schema detail.json`](https://github.com/mstuart/blood-spider/blob/v0.39.0/docs/detail.md) to follow the next listing and extract rows only from the linked books. Include listing requests in the depth and attempt budgets. A journal can resume both kinds of work and export just the details.

Use [`/..` in native XPath](https://github.com/mstuart/blood-spider/blob/v0.39.0/docs/query.md#read-a-value-from-a-parent-or-sibling) to reach the enclosing item from a title or link. Spider returns each parent once within the current scope.

## Check which product supplied a price

If the same row key now identifies a different item, Spider can [withhold the price](https://github.com/mstuart/blood-spider/blob/v0.39.0/docs/adaptive.md#catch-a-price-from-a-different-product) and report drift. Inspect existing snapshots and record a new one where the item needs SKU evidence.

## Choose a reader for saved stories

Use [`prose`](https://github.com/mstuart/blood-spider/blob/v0.39.0/docs/query.md#read-the-body-of-a-story) for the visible story body in plain text or Markdown. On [191 development articles](https://github.com/mstuart/blood-spider/blob/v0.39.0/benchmarks/publishers/PROSE.md), prose Markdown averaged 0.9446 word F1 by site. On [1,171 older pages](https://github.com/mstuart/blood-spider/blob/v0.39.0/benchmarks/daniel/PROSE.md), the existing article reader scored higher than prose. Check headings, leads and endings on a few of your own pages.

Python, Node.js and Rust clients can reuse [prose workers](https://github.com/mstuart/blood-spider/blob/v0.39.0/docs/integrations.md#read-larger-saved-pages). In reader batches, append `--large-file` to accept more than 2 MiB of HTML. Each encoded JSON line must still fit in 4 MiB including quotes and escapes.

## Recover an interrupted claim

Upgrade the [pipeline coordinator and workers](https://github.com/mstuart/blood-spider/blob/v0.39.0/docs/pipeline.md#connect-another-host) together. If the coordinator commits a lease and the reply gets lost, the worker can retry the same claim once. A retry during the lease returns the original work without consuming another attempt. Opening an older database adds a receipt table. Back up the queue first.
