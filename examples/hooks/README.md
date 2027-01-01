# Write a spider in Blood

[Headings](src/main.blood) is an application package that implements `spider.Spider` on its own state type. It reads pages in crawl order, keeps the first two pages with exactly one heading, and replaces each retained HTML body with its heading text. The executable writes a JSON array to stdout and lifecycle counts to stderr.

## Run the example

From the repository root, fetch dependencies once and start a loopback server.

```sh
blood pkg fetch
python3 -m http.server 8765 --bind 127.0.0.1 --directory examples
```

In another terminal, run the example on the directory index.

```sh
python3 examples/hooks/run.py http://127.0.0.1:8765/
```

The helper compiles this checkout and the [application package](package.blood) in a temporary Blood workspace. It uses the repository lockfile offline. The application itself is native Blood. For an existing application with the `spider` dependency, the essential call is

```blood
let state = Headings {}
let opts = spider.CrawlOptions { jobs: 1, depth: 1, limit: 10 }
let pages = spider.run_spider(url, opts, mut state)?
```

The call needs `std.sys.Process`, `std.sys.Clock`, `std.sys.Fs`, and `http.Client`. Handle `spider.CrawlError` in the caller. The [example application](src/main.blood) provides `spider.Network` and `http.Client.Reactor(spider.pool_config())` around the call. The callbacks are pure Blood methods. Store application data on the handler and perform I/O after the call. Use `open_crawl` and `next_page` directly for I/O between pages.

## Lifecycle

Only `on_page` is required. The same mutable state receives each call.

1. `on_start` receives the original seed before validation.
2. `on_page` receives a mutable copy of each successful page, including replayed checkpoint pages. Use `spider.Document.parse` or `spider.extract` here.
3. On success, `on_finish` receives `SpiderStats` with the delivered count `visited`, the retained count `kept`, and the early-stop flag `stopped`. The function returns the retained pages in callback order.
4. On failure, `on_error` receives the error and partial counts. The function propagates the error and skips `on_finish`. The caller still owns the handler and any data it recorded.

| Return from on_page | Keep edited page | Continue |
| --- | --- | --- |
| `.Keep` | Yes | Yes |
| `.Skip` | No | Yes |
| `.Stop` | No | No |
| `.KeepAndStop` | Yes | No |

The crawler handles same-origin navigation, robots rules, retries and limits. Link discovery and checkpoint writes happen before callbacks, so editing or skipping a page leaves its discovered links and saved version intact. A stop prevents the next batch. Other pages in the current batch may already have been fetched. Set `jobs` to 1 to minimize extra work. Retained pages allow up to 2 MiB of HTML each, 32 MiB of HTML in total and 8192 bytes per URL.
