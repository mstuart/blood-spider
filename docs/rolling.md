# Stream results while requests are in progress

Use `--rolling` when a downstream consumer can handle partial results. A late failure leaves previously written rows on stdout. Check the exit status before treating a crawl as complete.

On [1,000 local pages with mixed response times](https://github.com/mstuart/blood-spider/blob/main/benchmarks/mixed_rolling/RESULTS.md), rolling helped most at 16 jobs. For HTTP, try a window of 16. For HTTPS, compare a fixed window of 64 with rolling at 64. On that workload, increasing the HTTPS window from 16 to 64 had a bigger effect than adding rolling. Check the [option limits](#options-and-failures) before testing.

## Refill HTTP requests

Use `--rolling` with `crawl --stream` when one slow HTTP response leaves connections idle between request windows.

```sh
./spider crawl http://127.0.0.1:8000/ --stream --css h1 --depth 1 --limit 65 \
  --jobs 4 --window 16 --delay-ms 0 --retries 0 --rolling
```

Start with a fixed window if most responses finish together. In [128 local HTTP crawls](https://github.com/mstuart/blood-spider/blob/main/benchmarks/scheduling/RESULTS.md), rolling cut median elapsed time from 347 to 229 ms when four of 64 pages were slow. With equal delays, rolling delivered the first child sooner and took about the same time to finish. On 960 small pages with no added delay, it took 95 ms instead of 55 ms and used more CPU. [Compare earlier runs](https://github.com/mstuart/blood-spider/blob/main/benchmarks/sustained/COMPARE.md#rolling-http) before choosing settings for your own traffic.

Spider reads `robots.txt` and the seed page first. At each subsequent depth, it admits more pages in discovery order as requests finish. Output stays in discovery order. A slow first page can delay output. The coordinator stops admitting work when writing to a slow output stream or when it exhausts its buffer allowance. Up to four times the window size can be in progress or waiting for output, with a maximum of 64 pages. At most `--jobs` requests can run concurrently.

For each submitted request Spider reserves 2 MiB of page space until the response reaches the coordinator. Completed responses held for ordering count their decoded body length. The total page allowance is 2 MiB times `--window`. Process memory also includes headers, connection state, transient decoding and extraction.

Use an HTTP window from `--jobs` through 16.

## Give each worker a connection

For large HTTP responses, try `--rolling-per-worker`. Run the same crawl with each setting before choosing one for your site. Use a zero delay only where the site permits it.

```sh
./spider crawl http://127.0.0.1:8000/ --stream --css h1 --depth 1 --limit 65 \
  --jobs 4 --window 16 --delay-ms 0 --retries 0 --rolling-per-worker
```

With `--rolling` all workers draw from one connection pool. With `--rolling-per-worker` each worker can keep one HTTP connection open. Spider reuses the first available worker in the same order at every depth. A chain of single links can use the seed connection all the way through the crawl. A server can still close an idle connection.

Both settings use the same request limits, ordering and backpressure. Choose one flag per crawl. Only `--rolling` works with the HTTPS helper. For small, equally fast responses, try a fixed window first. [Compare the schedules on four workloads](https://github.com/mstuart/blood-spider/blob/main/benchmarks/scheduling/CONNECTIONS.md).

## Read HTTPS pages as they arrive

If response sizes vary, start with `--window 16`. In [a local comparison of three HTTPS windows](https://github.com/mstuart/blood-spider/tree/main/benchmarks/small_rolling), it processed 64 children of 1.8 MiB each in a median 337 ms. Window 64 stopped after the seed and 16 child rows. A smaller window can keep one large group from using the entire byte allowance.

Use the matching [HTTPS helper](https.md#refill-a-larger-https-window) and set `--window` between `--jobs` and 64. A window of 16 leaves room for sixteen full 2 MiB pages within the 32 MiB decoded limit. Update the helper together with the CLI, including when a larger window ends with a smaller group of pages. Replace the URL with a site where you can send concurrent requests without a delay.

```sh
./spider crawl https://example.com/ --https-pool ./spider-pool \
  --jobs 4 --window 16 --delay-ms 0 --retries 0 --depth 1 --limit 65 \
  --stream --rolling --css h1
```

On a [local HTTPS crawl with 256 child pages of about 512 kB each](https://github.com/mstuart/blood-spider/blob/main/benchmarks/refill_memory/INCREMENTAL.md), rolling reduced median peak sampled memory from 48.0 to 17.3 MiB across the CLI and helper. On 960 small pages it saved only 0.3 MiB and took longer. Both tests used four jobs and a window of 64.

The helper sends responses in discovery order. Spider can extract a heading and release its page while the helper fetches later URLs. A slow first page still delays output. If a response redirects, Spider buffers the rest of that window before it follows the redirect. This keeps later responses separate from the next request. The 32 MiB limits for wire bytes and decoded bytes still apply to the entire window.

If Spider reports `CrawlError.Limit` on a large HTTPS window, try `--window 16`. At 1.8 MiB per page, only 17 pages fit in a window. A smaller window still requires each page to fit within 2 MiB. Older helpers can report a wire limit as `CrawlError.Transport`. A disconnected helper can also cause that error.

On a trusted Linux host, try [memory-backed transfers](https.md#try-rolling-transfers) for groups of 2 to 16 pages. The default pipe avoids keeping a copy of the response in a shared file. [Compare the time and memory costs](../benchmarks/rolling_store/README.md) before choosing.

Leave off `--rolling` to wait for a complete window before emitting results. A failed exchange then discards that window. A positive robots delay forces serial operation in either mode.

## Continue after a child request fails

Add `--keep-going` if a missing or unavailable child page should leave a gap in your results while other pages continue. For example, run this against a local site you control that links to both a working page and a missing page.

```sh
./spider crawl http://127.0.0.1:8000/ --stream --rolling --keep-going \
  --css h1 --depth 1 --limit 65 --jobs 4 --window 16 --delay-ms 0 --retries 0 \
  --journal local-run --stats requests.json > headings.jsonl
```

If the seed succeeds and one child returns 404, expect the other headings in discovery order, a failure in `requests.json` and exit code `1`. Each failure has a zero-based visit index. Index zero is the seed. [Check the report](journal.md) before using the output as a complete result.

The same option works with `--rolling-per-worker` on HTTP and with `--rolling --https-pool ./spider-pool` on HTTPS. A failed child still occupies its place in the window until earlier pages finish. A failed seed, a server backoff request on a retryable response, an invalid worker reply or a failed journal write can still end the crawl with code `2`. The stats file may then describe an earlier run.

To recover after an interruption, repeat the command with `--resume` and a new output path. Spider replays saved results and continues with pending URLs. It skips committed failures. To retry those pages in a later crawl, use a new journal.

On a [local crawl with 94 failed requests in 1,000 attempts](https://github.com/mstuart/blood-spider/tree/main/benchmarks/rolling_failures), rolling returned 2,993 successful headings per second over HTTP, up from 1,180 with fixed windows. Peak sampled memory rose from 10.3 to 14.6 MiB. Over HTTPS, rolling returned 1,888 per second and fixed windows returned 1,929. Both schedules kept all 906 successes in order. Test with your own failure rate and page sizes before choosing a schedule.

## Options and failures

Both rolling options support raw pages, CSS, XPath, a schema, or one reader. To use a reader, replace `--css h1` in any example above with [`--articles`](articles.md), [`--collections`](collections.md), or [`--discover`](discover.md). You can add `--filter-controls` to `--collections`.

Article and collection readers skip pages with no matching text. Discovery writes a report for every page and exits with `1` if the crawl finds no items or any report contains JSON-LD issues. Spider still follows eligible links on pages that yield no results.

Both protocols require zero delay and zero retries. Use [`--journal DIR`](journal-window.md) to save each page before Spider writes its rows. Omit cookies, `--state`, automatic throttling, renderers and `--detail`. Positive robots crawl delays force serial operation. Redirects wait for current requests to drain and use the usual origin, robots, and path checks.

Each timeout starts when a worker opens a request. A retryable status with a nonempty `Retry-After` header stops admission without waiting for the body. A fatal error cancels outstanding work. Previously written lines remain valid, and the command exits with an error. Treat those lines as a partial result.

With `--https-pool`, complete headers can carry a backoff request even if the body ends early or times out. For example, a 429 with `Retry-After: 30` still stops the crawl when the final request in a window sends only part of its body. Spider discards that body. Wait at least 30 seconds before resuming the journal. Check the command's exit status before using an existing stats file.

Run `python3 -I -B scripts/rolling.py ./spider` to check these behaviors against a local HTTP fixture. For HTTPS run `python3 -I -B scripts/rolling_secure.py ./spider ./spider-pool`. To compare reader output, stats, and exit codes with fixed windows on both protocols, run `python3 -I -B scripts/rolling_readers.py ./spider ./spider-pool`.

On Linux, use `python3 -I -B scripts/rolling_stress.py ./spider` to check the same worker pool on one CPU, with blocked output and during cancellation. This command needs `taskset`.
