# Keep HTTP connections busy when a response is slow

Use `--rolling` with `crawl --stream` when one slow HTTP response leaves connections idle between request windows.

```sh
./spider crawl http://127.0.0.1:8000/ --stream --css h1 --depth 1 --limit 65 \
  --jobs 4 --window 16 --delay-ms 0 --retries 0 --rolling
```

On a [local test with four slow pages](https://github.com/mstuart/blood-spider/blob/main/benchmarks/refill_memory/RESULTS.md), rolling reduced median command time from 342 to 215 ms. On 960 small pages without added delays, it increased the time from 52 to 101 ms. Start with a fixed window if most responses finish together.

Spider reads `robots.txt` and the seed page first. At each subsequent depth, it admits more pages in discovery order as requests finish. Output stays in discovery order. A slow first page can delay output. The coordinator stops admitting work when writing to a slow output stream or when it exhausts its buffer allowance. Up to four times the window size can be in progress or waiting for output, with a maximum of 64 pages. At most `--jobs` requests can run concurrently.

For each submitted request Spider reserves 2 MiB of page space until the response reaches the coordinator. Completed responses held for ordering count their decoded body length. The total page allowance is 2 MiB times `--window`. Process memory also includes headers, connection state, transient decoding and extraction.

For HTTPS, use [a larger request window](https.md#refill-a-larger-https-window) with the matching helper.

Rolling mode requires an HTTP URL, a window from `--jobs` through 16, zero delay and zero retries. Use it with raw page output, CSS, XPath or a schema. Cookies, checkpoints, journals, automatic throttling, renderers, HTTPS pools, reader modes and `--keep-going` are incompatible. Positive robots crawl delays force serial operation. Redirects wait for current requests to drain and use the usual origin, robots and path checks.

Each timeout starts when a worker opens a request. A retryable status with a nonempty `Retry-After` header stops admission without waiting for the body. A fatal error cancels outstanding work. Previously written lines remain valid, and the command exits with an error. Treat those lines as a partial result.

Run `python3 -I -B scripts/rolling.py ./spider` to check these behaviors against a local HTTP fixture. On Linux, use `python3 -I -B scripts/rolling_stress.py ./spider` to check the same worker pool on one CPU, with blocked output and during cancellation. This second command needs `taskset`.
