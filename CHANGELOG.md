# Blood Spider 0.13.0

Spider can keep fetching pages when one request takes longer than the others. The persistent queue now handles concurrent exports more reliably and can move on to another origin while the first waits.

## Try a request window

On sites that allow concurrent requests without a delay, keep four requests in flight and queue up to 16 pages at one depth.

```sh
spider crawl https://example.org/ --https-pool ./spider-pool \
  --jobs 4 --window 16 --delay-ms 0 --retries 0 --depth 1 --limit 17 --stream
```

Use the matching helper from this release for HTTPS. Omit `--https-pool` for HTTP. [Request windows](https://github.com/mstuart/blood-spider/blob/v0.13.0/docs/https.md#keep-requests-moving-when-some-pages-are-slow) preserve discovery order. A larger window can delay the first streamed result and retain more HTML. Keep the default fixed batches for retries, cookies, checkpoints and automatic throttling.

On the [65-page local comparison](https://github.com/mstuart/blood-spider/tree/v0.13.0/benchmarks/windows), a window cut median time for mixed response times from 250 to 155 ms over HTTP and from 287 to 178 ms over HTTPS. With uniform HTTP responses, fixed batches were 4 ms faster.

## Upgrade persistent queues

Stop the workers, back up the closed queue directory and upgrade every worker and the coordinator together. The first write builds counts from existing tasks. Use the backup if you need to roll back.

- `frontier status` reads saved counts. Resubmitting completed URLs leaves their origins idle.
- `frontier export` keeps a consistent snapshot while other workers commit. Spider coordinates database cleanup with concurrent opens.
- `frontier work` can fetch from another origin while one waits. Use `--robots-ttl-ms 30000` to reuse a successful policy for up to 30 seconds in that worker. The default still checks each batch.

[Read the queue guide](https://github.com/mstuart/blood-spider/blob/v0.13.0/docs/frontier.md) and [inspect the million-URL comparison](https://github.com/mstuart/blood-spider/tree/v0.13.0/benchmarks/scale).

## Check article results

The reader handles more photo gallery layouts. Across 1,333 previously scored pages, three outputs changed and Spider recovered two additional wanted snippets. The packaged Linux check now scores every page and verifies all output digests and failure statuses against the reviewed report. Download `reader.json` with the archive and verify both against `SHA256SUMS.txt`.

On a separate [292-page test from 47 held-out domains](https://github.com/mstuart/blood-spider/tree/v0.13.0/benchmarks/unseen), Spider 0.12 and 0.13 had identical results. Spider scored 0.8829 F1 and missed 33 articles. Trafilatura 2.4 scored 0.9239. Check for empty results on unfamiliar sites.
