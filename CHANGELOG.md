# Blood Spider 0.14.0

Combine native XPath selectors, read more articles inside layout wrappers and reduce memory use during large downloads.

## Combine XPath selectors

```sh
spider extract examples/original.html --xpath '//h1 | //h2' --values
```

Spider returns each element once in document order. Distinct elements with identical text still produce separate values. A pipe inside a quoted string stays literal. The native engine accepts branches with the same projection and at most 32 steps across the expression. For different attributes, such as `//a/@href | //img/@src`, use the [XPath 1.0 command](https://github.com/mstuart/blood-spider/blob/v0.14.0/docs/xpath.md).

## Review article results

When the first pass finds no scored text, Spider checks for a single headed article inside a skipped layout. The new pass recovered 10 of 33 missed articles on the [Dragnet regression set](https://github.com/mstuart/blood-spider/blob/v0.14.0/benchmarks/unseen/diagnostics.md). The other 482 previously scored outputs across both splits stayed unchanged.

On [150 fresh WCXB articles](https://github.com/mstuart/blood-spider/tree/v0.14.0/benchmarks/wcxb), both Spider readers scored 0.9505 mean word F1. Trafilatura 2.4 scored 0.9681. Spider matched 34 articles exactly, skipped one and hit a reader limit on another. All 150 pages count toward the score.

## Plan large crawls

- Spider avoids copying response bodies and releases consumed HTTPS frames sooner. In [28 paired development runs](https://github.com/mstuart/blood-spider/tree/v0.14.0/benchmarks/bodies), median peak memory fell 28% to 41% across the four workloads. The largest responses took longer to finish.
- The queue reuses prepared SQL statements and parses each incoming URL once. The [import comparison](https://github.com/mstuart/blood-spider/tree/v0.14.0/benchmarks/ingest) showed consistent gains when each URL came from a different origin. The result for 50,000 URLs across 100 origins reversed on repeat.

Keep the CLI and HTTPS helper together. Verify the release archives and Linux reader report with `SHA256SUMS.txt`. Stop workers before upgrading a shared queue and use a single version across the coordinator and workers.
