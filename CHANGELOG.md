# Blood Spider 0.23.0

## Recover more of a story

[The article reader](https://github.com/mstuart/blood-spider/blob/v0.23.0/docs/articles.md#check-for-missing-sections) can now recognize sectioned guides, prose inside sharing controls, and some stories split across server-rendered HTML fragments. It reads the saved HTML without running scripts.

On [295 previously scored articles](https://github.com/mstuart/blood-spider/blob/v0.23.0/benchmarks/prospective/DEVELOPMENT.md), six empty results returned text and four partial results improved. Mean word F1 rose from 0.9287 to 0.9605. Spider also included more unwanted snippets, up from 5.37% to 5.99%. These are development results on known pages.

## Keep other sites moving after a robots timeout

When a request for `robots.txt` times out within a valid lease, [the queue worker](https://github.com/mstuart/blood-spider/blob/v0.23.0/docs/frontier.md) records the failures without visiting those pages. It continues with ready work on other sites. Use `frontier requeue` to retry the affected visits.

If the worker runs out of lease time or loses its connection to the pool, the batch stays pending for another worker.
