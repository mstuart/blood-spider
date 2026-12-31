# Reuse HTTPS connections during a crawl

Pass `--https-pool ./spider-pool` to `fetch` or `crawl` to keep HTTPS connections open across batches. Spider starts one worker for the command. A server that supports keep-alive can serve `robots.txt`, redirects, and pages on the same connection. Parallel requests can use multiple connections or share one over HTTP/2 when both endpoints support it.

Use a trusted local executable. Spider runs the file you name with your permissions and sends it the full request URLs, including query strings. The worker accepts one HTTPS origin per process. Omit the flag for plain HTTP or cookie jars.

## Build and verify the worker

On Linux or macOS, use a C11 compiler and the headers and library for libcurl 7.88 or later with TLS support. On Debian or Ubuntu, the development package is `libcurl4-openssl-dev`. Run the following commands from the repository root after [building Spider](../README.md#build-and-run). The tests require Python 3, the `openssl` command, and curl 8.4 or later for the default HTTPS comparison.

```sh
cc -std=c11 -O2 -Wall -Wextra -Werror pool/main.c -lcurl -o spider-pool
python3 pool/test.py ./spider-pool
python3 scripts/https.py ./spider ./spider-pool
```

Both tests use a loopback server and a temporary certificate authority. Expect `HTTPS pool checks passed` and `HTTPS CLI checks passed`. The tests check that requests share a socket, the worker returns responses in input order, and untrusted certificates fail.

If your libcurl build supports HTTP/2 and you have Node.js 18 or later, run this additional check.

```sh
python3 pool/http2.py ./spider-pool
```

The local HTTP/2 server waits for all 16 streams on the connection that served `robots.txt` before it sends any page responses. It also checks that a window with four active requests can refill while one stream is still open and that a fresh worker can share its first connection.

To compare fixed batches with [a larger window](../docs/https.md#keep-requests-moving-when-some-pages-are-slow), run the loopback benchmark.

```sh
python3 -I -B pool/throughput.py ./spider-pool
```

The runner times a fresh helper from startup through exit. Each run reads `robots.txt` and 64 pages over four HTTP/1.1 connections with TLS. It checks the request paths, response order, body bytes, and connection count. The two schedules use fixed batches of four or windows of 16 with four active requests.

The server waits 6 ms for each page in one workload. In the other, it waits 1 ms for 48 pages and 21 ms for 16 pages in shuffled order. The JSON includes medians and all nine measured rounds after a warmup. Pass `--baseline /path/to/older/spider-pool` to include an older helper using fixed batches. These times exclude the Spider CLI, link discovery, and extraction.

## Run a crawl

Replace the URL with an HTTPS site you have permission to crawl.

```sh
./spider crawl https://example.com/ --https-pool ./spider-pool --limit 10 --stream
```

Spider writes one JSON object per line. It checks robots rules and redirects, schedules retries, and decodes gzip and deflate. The worker issues one GET per URL and returns redirects for Spider to check. It neither stores nor sends cookies. Connections close when the worker exits.

For a private certificate authority, set `CURL_CA_BUNDLE` to the path of a trusted PEM bundle. The worker uses `SSL_CERT_FILE` if `CURL_CA_BUNDLE` is unset or empty. With neither variable set, libcurl uses its default trust configuration. If you see `CrawlError.Transport`, check that the worker can run, that the server certificate matches the hostname, and that its chain reaches a trusted root.

## Worker protocol

[Spider](../src/pool.blood) and the [worker](main.c) exchange batches over standard input and output. The default protocol is BSP1. Each batch starts with one ASCII line followed by one canonical HTTPS URL per line. Terminate each line with LF.

```text
BSP1 2 15000 2097152
https://example.com/a
https://example.com/b
```

The numbers specify the URL count (1 to 16), timeout per transfer in milliseconds (1 to 120000), and maximum body size in bytes (524288 for robots or 2097152 for pages). Each URL can contain up to 8192 bytes. The worker rejects credentials and fragments and pins the first valid host and effective port. Malformed framing ends the process with a nonzero exit code. Close stdin between batches to exit cleanly.

When a page batch has more URLs than active slots, Spider sends a BSW1 header instead. The fourth number limits active requests to 1 through 16. BSW1 accepts only the page size limit. Spider always uses BSP1 for robots.

```text
BSW1 3 15000 2097152 2
https://example.com/a
https://example.com/b
https://example.com/c
```

The worker starts `/a` and `/b` together. Whichever finishes first frees a slot for `/c`, which gets its own 15-second timeout. If a 408, 429, 500, 502, 503, or 504 response carries a nonempty `Retry-After` header while requests remain queued, the worker exits with a failure before issuing another GET. It returns no frames for that batch.

Both protocols use the same response format. Read one binary frame per URL in input order. Each frame starts with seven little-endian unsigned 32-bit integers. The first two are the result code and HTTP status. The remaining five give the byte lengths of `Content-Type`, `Location`, `Retry-After`, `Content-Encoding`, and the body. The corresponding bytes follow in that order without separators. The worker trims header whitespace and removes chunk framing. It leaves content encodings intact. Spider enforces the body limit again after decompression.

| Code | Meaning |
| --- | --- |
| 0 | Complete HTTP response, including 4xx and 5xx statuses |
| 1 | Transient network failure |
| 2 | Timeout |
| 3 | Body exceeds the transfer limit |
| 4 | Rejected URL, failed certificate check, or other transport failure |
| 5 | Invalid response metadata, including duplicate fields or values over 8192 bytes in the four headers above |

For every nonzero result code, the status and lengths are zero. The worker flushes stdout after each batch.
