# Blood Spider 0.53.0

## Copy highlighted code

Run `spider prose file.html --markdown` to keep indentation in a [numbered listing](https://github.com/mstuart/blood-spider/blob/v0.53.0/docs/query.md#read-a-numbered-source-listing). Spider now keeps tabs, blank lines and spaces between supported syntax spans. It still skips line-number links. The reader copied [four of four listings](https://github.com/mstuart/blood-spider/tree/v0.53.0/benchmarks/numbered_code#what-changes-with-highlighting) exactly, up from three. All four use the same table structure.

## Recover long articles

The reader recognizes more stories inside forms with hidden inputs, text separated by line breaks and tables with formatted labels. On [388 known pages](https://github.com/mstuart/blood-spider/tree/v0.53.0/benchmarks/reader_throughput#which-pages-improved-in-053), three scores improved and 385 stayed the same. Word F1 rose from 0.8445 to 0.8493. Trafilatura scored 0.8623 and returned text on one more page.

## Limit each request in a crawl

Set [the request deadline](https://github.com/mstuart/blood-spider/blob/v0.53.0/docs/integrations.md#set-a-request-deadline) in Python, Node.js or Rust when a single slow page can block your stream. Allow more time for the next result if a crawl has retries or delays. [Read the stream to completion](https://github.com/mstuart/blood-spider/blob/v0.53.0/docs/integrations.md#finish-or-cancel-a-crawl) before treating the exported rows as a complete catalog.
