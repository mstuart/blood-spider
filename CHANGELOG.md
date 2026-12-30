# Blood Spider 0.7.0

- [Resume a large crawl](https://github.com/mstuart/blood-spider/blob/v0.7.0/docs/journal.md) with `--stream --journal DIR`. Spider saves page segments before committing a batch and replays the committed pages on resume. Write to a fresh destination to avoid duplicates. Existing `--state` files still work.
- Add `--keep-going --stats requests.json` to finish other pages after a child request fails. Check the exit code and the report for missed requests. A failed seed still stops the run.
- [Reuse prepared selectors](https://github.com/mstuart/blood-spider/blob/v0.7.0/docs/prepared.md) across pages, or use one parsed document to read article text, JSON-LD, Markdown and discovered records.
- Validate cookie files before contacting the server. Use empty private files or valid Netscape cookie jars.
- Reject oversized link trees and incomplete HTTP 206 responses. The article reader reproduced the previous output and status on 1,333 pages across three corpora.

Blood consumers using `CrawlSession.close` now need the `std.sys.Fs` capability as well as `std.sys.Process` to release the journal lock. Use `crawl_report` to receive buffered results when `keep_going` is enabled.
