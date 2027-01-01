# Reuse HTTPS connections during a crawl

Pass `--https-pool ./spider-pool` to `fetch` or `crawl` to keep HTTPS connections open across batches. Spider starts one worker for the command. A server that supports keep-alive can serve `robots.txt`, redirects, and pages on the same connection. Parallel requests can use multiple connections or share one over HTTP/2 when both endpoints support it.

Use a trusted local executable. Spider runs the file you name with your permissions and sends it the full request URLs, including query strings. The worker accepts one HTTPS origin per process. Omit the flag for plain HTTP or cookie jars.

## Build and verify the worker

On Linux or macOS, use a C11 compiler and the headers and library for libcurl 7.88 or later with TLS support. On Debian or Ubuntu, the development package is `libcurl4-openssl-dev`. Run the following commands from the repository root after [building Spider](../README.md#build-and-run). The tests require Python 3, the `openssl` command, and curl 8.4 or later for the default HTTPS comparison.

```sh
cc -std=c11 -O2 -Wall -Wextra -Werror pool/main.c -lcurl -o spider-pool
python3 pool/test.py ./spider-pool
python3 -I -B pool/incremental.py ./spider-pool
python3 -I -B pool/reuse.py ./spider-pool
python3 -IBS scripts/rolling_budget.py ./spider ./spider-pool
python3 scripts/https.py ./spider ./spider-pool
```

These tests use a loopback server and a temporary certificate authority. Expect `HTTPS pool checks passed` and `HTTPS CLI checks passed` from the first and last checks. They cover connection reuse, ordered responses and rejection of untrusted certificates.

The worker keeps room in libcurl's cache for all 16 connections between batches. The reuse test requires four successive HTTP/1.1 windows to use the same 16 TLS connections. A server can still close idle connections.

If your libcurl build supports HTTP/2 and you have Node.js 18 or later, run this additional check.

```sh
python3 pool/http2.py ./spider-pool
```

The local HTTP/2 server waits for all 16 streams on the connection that served `robots.txt` before it sends any page responses. It also checks that windows of 16 and 64 URLs with four active requests can refill while one stream is still open and that a fresh worker can share its first connection.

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

For up to 16 pages with more URLs than active slots, Spider sends a BSW1 header instead unless it uses the optional memory store. The fourth number limits active requests to 1 through 16. BSW1 accepts only the page size limit. Spider always uses BSP1 for robots.

```text
BSW1 3 15000 2097152 2
https://example.com/a
https://example.com/b
https://example.com/c
```

The worker starts `/a` and `/b` together. Whichever finishes first frees a slot for `/c`, which gets its own 15-second timeout. If a 408, 429, 500, 502, 503, or 504 response carries a nonempty `Retry-After` header while requests remain queued, the worker exits with a failure before issuing another GET. It returns no frames for that batch.

For [larger windows](../docs/https.md#refill-a-larger-https-window), Spider sends BSR1 with the same four fields as BSW1. BSR1 accepts 17 through 64 page URLs and 1 through 16 active requests. It always uses the pipe. The helper flushes completed responses in input order as soon as all preceding responses are available. It stops admitting queued requests on the same backoff signals. Discard the entire window if any frame is missing or invalid. A helper that predates BSR1 exits on this header. No earlier protocol requires an upgrade.

For [rolling output](../docs/rolling.md#read-https-pages-as-they-arrive), groups of 2 through 16 pages use BSI1 by default with the same four fields and ordered pipe replies as BSR1. The job count cannot exceed the group size. This includes the last group of a larger window. A single page can still use BSP1. Update the helper with the CLI. An older helper rejects BSI1 before issuing any requests for that group.

BSR1, BSI1 and BSM2 limit the sum of transferred body bytes to 32 MiB across the window, including bodies already sent to the parent. Spider independently checks that limit and caps the total after decompression at 32 MiB. The usual per-page and header limits still apply. Allow additional memory for headers, connection state and buffers in both processes.

The protocols use the same response format. Read one binary frame per URL in input order. Each frame starts with seven little-endian unsigned 32-bit integers. The first two are the result code and HTTP status. The remaining five give the byte lengths of `Content-Type`, `Location`, `Retry-After`, `Content-Encoding`, and the body. The corresponding bytes follow in that order without separators. The worker trims header whitespace and removes chunk framing. It leaves content encodings intact. Spider enforces the body limit again after decompression.

| Code | Meaning |
| --- | --- |
| 0 | Complete HTTP response or a server backoff with no body |
| 1 | Transient network failure |
| 2 | Timeout |
| 3 | A body or the whole window exceeds its transfer limit |
| 4 | Rejected URL, failed certificate check, or other transport failure |
| 5 | Invalid response metadata, including duplicate fields or values over 8192 bytes in the four headers above |

If the worker receives complete headers for a 408, 429, 500, 502, 503, or 504 with a nonempty `Retry-After`, a truncated body or receive timeout still leaves the backoff in effect. When no requests remain queued, the worker sends code 0 with only the status and `Retry-After`. It discards the partial body and its encoding. Spider can then stop a windowed crawl or save a valid delay for the origin in the frontier. Size limits and invalid response metadata still cause errors.

For every nonzero result code, the status and lengths are zero. The worker flushes stdout after each batch.

If the BSR1 wire limit stops a refill while URLs are still queued, the worker sends a final code 3 frame after the ordered prefix, then exits with an error. This frame applies to the whole window. It can arrive while earlier URLs are still in progress. Treat a missing or truncated frame as a transport failure.

## Opt in to memory-backed window transfers on Linux

For large responses on a trusted Linux host, try the optional worker setting below. Leave it unset for the regular pipe transport. Set `SPIDER_POOL_MEMFD=1` for fixed windows only. Use `2` for both fixed and rolling windows with a matching worker. All other values leave the feature off.

```sh
SPIDER_POOL_MEMFD=1 ./spider crawl https://example.com/ --https-pool ./spider-pool \
  --jobs 4 --window 4 --delay-ms 0 --retries 0 --stream
```

Use this setting only when every process that can inspect your worker's file descriptors is trusted with the response bodies. A process running as your user with access to `/proc/<worker-pid>/fd` may read current or previous response bytes while the worker is alive. A process that opens the file can retain its own descriptor even after the worker exits. The worker uses an unnamed memory-backed file with owner-read permission. Once enabled, it stages batches of up to 16 URLs there, including robots, small responses and replies sent in full on the pipe. It reserves 32 MiB of address space in 16 slots of 2 MiB each. Pages can remain resident until the worker exits. The client reads bodies into separate owned buffers.

The worker offers this protocol only after receiving the first ordinary request. Descriptor 3 must be free. The kernel must support `memfd_create` and seals against growth, shrinkage and future writes. With older peers, an unavailable descriptor, a file size limit below 32 MiB, missing kernel support or inaccessible `/proc`, the client keeps all bodies on the pipe. The worker always checks TLS and enforces the existing per-response size limits.

For fixed windows, when Spider verifies the store, it sends BSM1 for each page batch of up to 16 URLs, even when the remaining request count fits within `--jobs`. The worker gets at most one active slot per requested URL. Robots requests, including redirected policy checks, and crawls without `--window` still use BSP1.

With `SPIDER_POOL_MEMFD=2` the worker advertises the file as `spider-bsm2`. Spider can then send BSM2 for rolling groups of 2 through 16 URLs. BSM2 takes the four BSI1 fields and uses the same body slots and length cutoff as BSM1. The worker sends frames in input order as each prefix becomes available. A larger group still uses BSR1. A final smaller group may use BSM2.

The client checks the offered file before sending a request. A 0.59 helper ignores the new setting, and a 0.59 CLI ignores the new filename. Either pairing falls back to the pipe. Use `python3 -IB scripts/rolling_store.py ./spider ./spider-pool` from the repository root to test the handoff and fallback.

The optional BSM1 request uses the BSW1 fields. The frame header still gives the full wire body length. Bodies shorter than 65,536 bytes follow their metadata as usual. Larger bodies, including exactly 65,536 bytes, are omitted from the pipe and read from the worker's descriptor 3 at the zero-based frame index times 2,097,152. Only a client that opened and verified the 32 MiB store before the window may send BSM1. Consume all bodies before sending another request, which can reuse their slots. Invalid metadata, failed body reads and timeouts follow the existing error paths. A failed handoff never automatically reissues a window through another protocol. On a Linux host that supports this mode, run `python3 -I -B pool/store.py ./spider-pool` to exercise the opt-in, fallback, limits and slot reuse.
