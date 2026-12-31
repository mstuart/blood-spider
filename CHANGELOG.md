# Blood Spider 0.15.0

A selector can keep returning a number after a page swaps fares and taxes. Spider now checks the labels behind the number, including grouped table headings and names composed from multiple IDs.

## Check a saved field

The CLI rebuilds associations from your saved HTML. Start in strict mode, then review [how field recovery works](https://github.com/mstuart/blood-spider/blob/v0.15.0/docs/adaptive.md) before enabling it.

On [294 generated checks](https://github.com/mstuart/blood-spider/tree/v0.15.0/benchmarks/associations), Spider 0.14 published 210 incorrect prices. In strict mode 0.15 published 75 correct prices and withheld the rest. With `--recover-at 75` it returned all 222 valid prices and withheld 72 values whose labels were missing, ambiguous or changed. The custom ElementTree reader got the same result. These fixtures measure a specific class of layout changes.

## Resume a crawl and wait for browser data

- Run `spider frontier requeue DIR --limit 25 --delay-ms 5000` to [retry transient failures](https://github.com/mstuart/blood-spider/blob/v0.15.0/docs/frontier.md). Check for older failures first. Earlier workers didn't retain final `Retry-After` hints. Stop workers before upgrading and keep the CLI and HTTPS helper together.
- Use `waitApi` in a [browser plan](https://github.com/mstuart/blood-spider/blob/v0.15.0/examples/browser-api.json) when a click triggers a background request. If you need the updated DOM, wait for that element too.

## Check article quality

The reader can now handle 1,024 nested elements and reports which limit it reached. On the [150-page WCXB replay](https://github.com/mstuart/blood-spider/tree/v0.15.0/benchmarks/depth), one previously rejected document produced text with 23.94% word precision. Mean word F1 rose from 0.9505 to 0.9529. Four-word sequence F1 fell from 0.9549 to 0.9538. On a separate [1,333-page replay](https://github.com/mstuart/blood-spider/blob/v0.15.0/benchmarks/reader-0.15.0.json), Spider recovered all three requested passages from one page and left the other 1,332 outputs unchanged.

Verify the archives and Linux reader report against `SHA256SUMS.txt`.
