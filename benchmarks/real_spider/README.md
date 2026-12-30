# Sequential spider benchmark

[The runner](../spiders.py) times complete Blood Spider and Scrapling crawls against the same local site. In this run, Blood Spider 0.3.0 with [HTTPS pooling](../../docs/https.md) used one connection for all 26 requests. Its median process time was 31 ms. The default HTTPS transport used 26 connections and took 516 ms.

## Results

The table shows medians across 11 fresh processes per case on a shared Linux x86-64 host with an AMD EPYC 9V74. Both servers used HTTP/1.1 with keep-alive. Scrapling ran on CPython 3.12.14.

| Protocol | Client | Process time (ms) | Request span (ms) | Connections |
| --- | --- | ---: | ---: | ---: |
| HTTP | Blood Spider 0.2.0 | 11.065 | 4.095 | 1 |
| HTTP | Blood Spider 0.3.0 | 10.806 | 4.573 | 1 |
| HTTP | Scrapling Spider 0.5.4 | 1,366.493 | 307.728 | 1 |
| HTTPS | Blood Spider 0.2.0 | 432.300 | 407.681 | 26 |
| HTTPS | Blood Spider 0.3.0, default | 516.060 | 496.052 | 26 |
| HTTPS | Blood Spider 0.3.0, `--https-pool` | 31.009 | 6.616 | 1 |
| HTTPS | Scrapling Spider 0.5.4 | 1,267.748 | 306.874 | 1 |

The default HTTPS median rose from 0.2.0 to 0.3.0. Individual runs varied substantially, from 335 to 925 ms on 0.2.0 and 391 to 866 ms on 0.3.0. This comparison cannot isolate the cause of the difference. The results apply to short sequential crawls on loopback. Network latency, parallel requests, and long-lived workers can change the relative costs.

## What the clients do

Each client checks `/robots.txt`, fetches the index, discovers 24 links, and follows them in order. Each linked page has 30 titles matching `article.product a.title` and one decoy. The runner checks all 26 request paths and all 720 ordered pairs of source URL and decoded title, including during warmup. It rejects failed checks and incomplete crawls. Both servers use the [existing crawl fixture](../crawl.py), with 108,385 uncompressed response body bytes per crawl. They allow connection reuse and set `TCP_NODELAY`.

Blood Spider uses `crawl --jobs 1 --depth 1 --delay-ms 0 --retries 0`. Its JSONL output includes field checks. The [Scrapling client](client.py) calls `Spider.start()`, enables robots checks, and follows links through the scheduler with one active request. A single static `FetcherSession` sends a named user agent, disables retries and browser impersonation, and verifies TLS. The client writes each scraped item to JSONL with the source and value. No client launches a browser.

Scrapling 0.5.4 [waits 10 ms when at capacity and 50 ms when the queue is empty with work in flight](https://github.com/D4Vinci/Scrapling/blob/5ada7ab81b4e82423b78b95f71a716182730f8b8/scrapling/spiders/engine.py#L419-L434). Those waits matter on loopback. These numbers include scheduler behavior, Python imports, and differences in output size. For selector costs alone, see the [saved HTML benchmark](../README.md#saved-html).

## How to read the measurements

The runner shuffles the seven cases with a fixed seed each round. It discards one warmup round and measures 11 rounds, using a fresh process for each case. Filesystem caches can stay warm. The [raw samples](results.json) include the execution order, binary hashes, dependency versions, and per-crawl counts.

- **Process time** runs from before process creation through stdout capture and exit. It excludes fixture setup and the runner's checks.
- **Request span** runs from the server receiving the robots request headers through receiving the last page's request headers. It excludes startup, initial TLS setup, the final response, and any subsequent work.
- **Connections** counts sockets the server accepted during each process. Each HTTPS socket completes a TLS handshake.

The servers bind to `127.0.0.1` on ephemeral ports. OpenSSL generates a temporary self-signed certificate with that IP address in its subject alternative name. The runner supplies the trust file to child processes through `SSL_CERT_FILE` and `CURL_CA_BUNDLE`. Scrapling passes the file path to curl-cffi. Certificate and address verification stay enabled. The runner removes the key and certificate after the run.

## Reproduce the comparison

Start in the repository root with the current `spider` and `spider-pool` executables. Install Python 3.12, OpenSSL 3, and curl 8.4 or later. Extract the [0.2.0 release](https://github.com/mstuart/blood-spider/releases/tag/v0.2.0) separately after checking its SHA-256 sum. Replace `/path/to/v0.2.0/spider` with the extracted executable's path.

```sh
python3 -m venv benchmarks/.venv
. benchmarks/.venv/bin/activate
python -m pip install -r benchmarks/real_spider/requirements.txt
python benchmarks/spiders.py --baseline /path/to/v0.2.0/spider --out benchmarks/local-spiders.json
```

Add `--quick` for one measured round. The Python dependencies include Scrapling's fetcher extras. You can check the published fixture hashes, sample counts, and medians with only the Python standard library.

```sh
python3 benchmarks/spiders.py --verify
```
