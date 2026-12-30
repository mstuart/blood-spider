# Blood Spider 0.9.0

- [Export a crawl offline](https://github.com/mstuart/blood-spider/blob/v0.9.0/docs/offline.md). Use `spider export DIR --schema FILE` to stream records from committed pages, including an interrupted journal. No HTTP client, renderer or cookie jar is needed.
- [Check schema coverage](https://github.com/mstuart/blood-spider/blob/v0.9.0/docs/audit.md). Run `spider audit DIR --schema FILE --min-coverage 80` to count missing values, conflicting witnesses and duplicate keys without printing the original content. Check `pending` for work left in the queue.
- [Collect dynamic rows by key](https://github.com/mstuart/blood-spider/blob/v0.9.0/docs/browser.md#collect-rows-by-key). Distinct products can have the same price. Spider keeps the IDs separate and reports alternate observations if the price changes.
- [Review pipeline conflicts](https://github.com/mstuart/blood-spider/blob/v0.9.0/docs/pipeline.md). If sources disagree about a record, `export` withholds that key. Use `python3 -m pipeline conflicts DB` to see all competing values.
- Compare [live and offline extraction](https://github.com/mstuart/blood-spider/tree/v0.9.0/benchmarks/replay) and download `reader.json` for the packaged Linux reader’s output hashes on 1,333 pages.

## Upgrade the Python pipeline

Stop old workers and back up the SQLite database before opening it in 0.9. The new pipeline migrates the database on first open. Older workers cannot use the new schema. Prior versions discarded duplicate observations. The migration preserves the retained record and reports historical counts as `legacy_duplicates`. It cannot recover discarded values.

`work`, `export` and `conflicts` return exit code 1 while conflicts remain. Review those results before importing the uncontested rows.
