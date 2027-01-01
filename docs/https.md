# Reuse HTTPS connections

For a crawl that reads many pages from one HTTPS site, pass `--https-pool` and the path to a trusted `spider-pool` executable. Spider starts one helper and shares its connections across the robots check, page batches, redirects and retries.

## Transfer large responses on Linux

For a windowed HTTPS crawl on a trusted Linux machine, try the following setting and compare it with the same command without the setting.

```sh
SPIDER_POOL_MEMFD=1 ./spider crawl https://example.com/ --https-pool ./spider-pool \
  --jobs 4 --window 4 --delay-ms 0 --retries 0 --stream
```

The worker stages responses in a 32 MiB memory-backed file. Spider can read window bodies of at least 65,536 bytes directly from it. The option defaults off. It can reduce copying, but it can also retain response data for the worker's lifetime. Other processes that can inspect the worker's descriptors can open the file, read response bytes and retain access after the worker exits. Leave this off on shared hosts and for sensitive data.

Here the window holds up to four pages. Spider can use the file even when all four requests start together or fewer pages remain. For sites with uneven response times, a larger window lets new requests start as soon as a slot opens. It also retains more page bodies.

Read the [requirements and fallback behavior](../pool/README.md#opt-in-to-memory-backed-window-transfers-on-linux) and [compare HTTPS measurements](../benchmarks/poolstore/README.md). Small responses still use the pipe.

### Try rolling transfers

For [rolling HTTPS](rolling.md#read-https-pages-as-they-arrive), use `SPIDER_POOL_MEMFD=2` with the matching CLI and worker on Linux. Groups of 2 to 16 pages can use the file as soon as each response is ready in order. Larger groups still use the pipe. Setting `1` enables the file for fixed windows only. The same privacy and memory limits apply to both settings.

## Choose a transport

| Workload                                              | How to run it                                                                                      |
| ----------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| Plain HTTP                                            | The built-in client pools connections automatically.                                               |
| HTTPS on Linux or macOS, without cookies              | Pass `--https-pool ./spider-pool` to use libcurl and reuse connections when the server permits it. |
| HTTPS on Windows, persistent cookies or request plans | Omit the flag. Spider uses curl 8.4 or later for each request.                                     |

The Linux and macOS [release archives](https://github.com/mstuart/blood-spider/releases) contain both executables. With [Homebrew](homebrew.md), pass `--https-pool "$(command -v spider-pool)"`. Inside the [container](docker.md), use `--https-pool /usr/local/bin/spider-pool`.

To build from source, follow the [CLI build steps](pages/start.md#build-the-cli), then run the command below. You'll need a C11 compiler and libcurl 7.88 or later with TLS support. On Debian and Ubuntu, install `libcurl4-openssl-dev`.

```sh
cc -std=c11 -O2 -Wall -Wextra -Werror pool/main.c -lcurl -o spider-pool
```

## Crawl one site

Replace the URL with an HTTPS site you have permission to crawl.

```sh
./spider crawl https://example.com/ --https-pool ./spider-pool \
  --jobs 2 --depth 1 --limit 10 --stream
```

Expect one JSON line per page with its URL, status, depth and HTML. Add `--css h1` to receive just the headings and field checks. A site can return fewer than ten pages. Inspect the exit status before treating the output as complete.

The helper runs with your permissions and receives full URLs including query strings. Supply its path yourself. Never let a remote page or a customer choose it. The helper checks certificates and hostnames, allows one HTTPS origin per crawl and leaves redirect decisions to Spider. If the server and libcurl support HTTP/2, parallel requests can share a single connection. Otherwise, parallel requests can open separate connections.

Spider rejects the flag on an HTTP seed or with `--cookies`. A worker failure stops the run. To use a private certificate authority, point `CURL_CA_BUNDLE` at a trusted PEM file. If the variable is empty, Spider checks `SSL_CERT_FILE`, then uses libcurl's default trust configuration. Check the [worker tests](../pool/README.md) to diagnose a transport error.

## Keep requests moving when some pages are slow

By default, Spider waits for every request in a batch to finish before it starts the next batch. Use `--window` to queue more pages at the same depth than you want to fetch at once. The helper starts the next queued request as soon as a slot opens. Spider still returns pages in discovery order after the window finishes, so a larger window can delay streamed output and hold more HTML in memory.

Use the matching `spider-pool` executable and a site that permits concurrent requests without a delay. This example queues up to 16 URLs and runs at most four requests at a time.

```sh
./spider crawl https://example.com/ --https-pool ./spider-pool \
  --jobs 4 --window 16 --delay-ms 0 --retries 0 --depth 1 --limit 17 --stream
```

Set `--window` to at least `--jobs`. The maximum is 16 for HTTP and 64 for HTTPS with the current helper. Keep `--jobs` at 16 or fewer. Set both `--delay-ms` and `--retries` to zero. You can't combine a window with `--auto-throttle`, `--cookies`, or `--state`. To resume a windowed crawl, add [`--stream --journal DIR`](journal-window.md). A positive robots crawl delay forces one request at a time.

Each request gets its own timeout when the helper starts it. A retryable response with a nonempty `Retry-After` header stops the crawl. If URLs are still queued in the helper, it stops before starting them and Spider reports a transport error.

For HTTP URLs, omit `--https-pool`. The native client counts timeout from window submission, including time waiting for a slot. The HTTPS helper starts a separate timer for each active request. The native client can finish a window it has already accepted before Spider sees a retry response. It stops before scheduling the next window. See [measured HTTP and HTTPS timings](../benchmarks/windows/) for pages with uniform and mixed response times.

### Refill a larger HTTPS window

If a few slow pages regularly hold up the next 16 URLs, try a larger window on a site that permits concurrent requests without a delay. Rebuild [the HTTPS helper](../pool/README.md#build-and-verify-the-worker) first. This example lets up to four requests run at once across 64 children of the seed.

```sh
./spider crawl https://example.com/ --https-pool ./spider-pool \
  --jobs 4 --window 64 --delay-ms 0 --retries 0 --depth 1 --limit 65 --stream
```

The helper sends completed responses to Spider in order while other requests continue. By default Spider waits for the full window before emitting its pages. A larger window can increase the time to the first child result. A failed exchange discards that window, including any responses the helper already sent. Check the exit status even if you received earlier results.

To extract each available page sooner, add [`--rolling`](rolling.md#read-https-pages-as-they-arrive). A failure can then leave part of a window on stdout. A redirect delays subsequent rows until the rest of the window has arrived.

On a [local test with 256 pages of about 512 kB each](https://github.com/mstuart/blood-spider/blob/main/benchmarks/refill_memory/RESULTS.md), a window of 64 reduced the median elapsed time from 424 to 333 ms. Peak sampled memory across Spider and the helper rose from 29.4 to 47.7 MiB.

Each window allows up to 32 MiB of response bodies on the wire and 32 MiB after decompression. The 2 MiB limit per body still applies. If you reach a limit or use an older helper, try `--window 16` or smaller. Spider never automatically repeats a failed window. Batches of more than 16 URLs travel over the pipe even when the Linux memory store is enabled.

## Stream from Blood

Set `CrawlOptions.https_pool` when calling `fetch`, `crawl` or `run_spider`. To pull one page at a time, use `open_session`. Supply the same effects and HTTP reactor as the [hooks example](../examples/hooks/src/main.blood).

```blood
let opts = spider.CrawlOptions { https_pool: "./spider-pool", limit: 10 }
let session = spider.open_session(url, opts)?
defer spider.CrawlSession.close(move session)
while session.next_page()? is .Some(page) {
    std.sys.Stdio.eprintln(page.url)
}
```

Closing the session releases the helper even if the loop exits early. The original `open_crawl` iterator still works without a helper. It rejects a nonempty `https_pool` path because it has no close operation.

## Bound the amount of retained HTML

Without `--state`, a streaming crawl releases each completed batch of pages before it schedules the next. The queue and visited URLs last until the crawl ends. With `--state`, Spider keeps up to 32 MiB of HTML so it can replay earlier pages. The same budget applies to a buffered crawl.

Spider accepts gzip and both zlib-wrapped and raw deflate. For a deflate response with a valid zlib header, Spider verifies the checksum. Raw deflate has no checksum. The 512 KiB robots limit and 2 MiB page limit apply separately to the encoded body and the decoded bytes. An unsupported encoding, damaged stream or failed checksum stops the transfer.

## Check request ordering locally

From a source checkout with the Linux helper built, run the loopback checks. They need Python 3.12, OpenSSL and Node.js. The second check needs a libcurl build with HTTP/2 support.

```sh
python3 -IBS pool/wide.py ./spider-pool
python3 -IBS pool/http2.py ./spider-pool
```

The first check reads `robots.txt` over HTTP/1.1. The server then waits for all 16 page requests, sends the replies in reverse order and checks that the helper returns them in input order. This measures a warmed connection. On a fresh origin, libcurl can wait for the first response while it determines whether it can share the connection. Avoid assuming that the first 16 requests will arrive together.

The second check requires concurrent HTTP/2 streams on a single connection. Both checks use a temporary local server and certificate.
