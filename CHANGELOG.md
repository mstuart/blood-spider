# Blood Spider 0.51.0

## Keep the successful rows of a rolling crawl

Use [`--rolling --keep-going`](https://github.com/mstuart/blood-spider/blob/v0.51.0/docs/rolling.md#continue-after-a-child-request-fails) with `--stream` and `--stats` to keep successful rows in discovery order. Exit code `1` means some child requests failed. Check their visit indexes in the report. Resuming a journal replays the saved output and skips committed failures. A failed seed or a journal write error can still stop the crawl with code `2`.

On [1,000 local requests with 94 failures](https://github.com/mstuart/blood-spider/tree/v0.51.0/benchmarks/rolling_failures), rolling returned 2,993 successful headings per second on HTTP. Fixed windows returned 1,180 and an ordered aiohttp and lxml client returned 1,338. Rolling used 4.3 MiB more peak sampled memory than fixed windows on HTTP. On HTTPS, rolling used less memory and lost four of six speed comparisons with fixed windows.

## Plan for the first queue retry

[`frontier requeue`](https://github.com/mstuart/blood-spider/blob/v0.51.0/docs/frontier.md#plan-for-the-first-retry-on-an-older-queue) now indexes failed visits. On a [49,152-task queue with three failures](https://github.com/mstuart/blood-spider/tree/v0.51.0/benchmarks/frontier_retry), median retry time fell from 21.06 to 10.99 ms with the index. Creating it on the first retry raised the median from 24.30 to 64.28 ms on an older queue.

## Catch process startup failures in Node.js

When the operating system runs out of file descriptors, JavaScript batch, session and crawl calls now report `SpiderError`. Check `error.cause.code` for `EMFILE` before retrying.
