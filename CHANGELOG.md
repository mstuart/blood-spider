# Blood Spider 0.22.0

## Recover two article layouts

Spider now recognizes a story nested inside sharing controls and retries an article parse when a malformed Internet Explorer conditional hides the start of the page. [All 23 previously empty articles](https://github.com/mstuart/blood-spider/blob/v0.22.0/benchmarks/unseen/body.md) returned text. The other 469 Dragnet results stayed unchanged.

On [295 previously unscored articles](https://github.com/mstuart/blood-spider/blob/v0.22.0/benchmarks/prospective/RESULTS.md), 0.22 and 0.21 produced identical outputs. Trafilatura had higher mean word F1, 0.9442 versus 0.9287. Spider returned 57 exact matches versus 39, and six empty results versus zero.

## Reuse the saved key index

[Extraction sessions](https://github.com/mstuart/blood-spider/blob/v0.22.0/docs/integrations.md#reuse-a-worker-across-batches) and the batch CLI now index a verified snapshot once. With three current keys and a 750-row snapshot, median time per 32 pages fell from 5.45 ms to 1.32 ms in [36 paired rounds](https://github.com/mstuart/blood-spider/tree/v0.22.0/benchmarks/indexing). Strict mode accepts a subset. Recovery still requires every saved key.

A schema-only batch skips unused label and fingerprint work. The client APIs and the on-disk snapshot format are unchanged.
