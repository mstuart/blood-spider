# Measure ordered partial crawls

Compare Spider's fixed and rolling `--stream --keep-going` schedules with an [aiohttp and lxml client](client.py) on the same IPv4 loopback origin. The run measures **successful headings per second** and **peak sampled memory** separately. It tests crawls where some children return HTTP 404 or 503. Timeouts, disconnects, redirects and retry policies are outside this workload.

## Measured results for 0.55

On the [0.55 rerun](results55.json), all three clients delivered the same 906 headings and reported the same 94 failures on each 1,000-page crawl. The rolling schedule finished ahead of the aiohttp and lxml client in all six HTTP rounds and five of six HTTPS rounds. The active rate excludes startup. It favored rolling in five rounds on each transport.

| Transport | Client | Successes/s | Active successes/s | CPU ms | Peak tree PSS MiB |
| --- | --- | ---: | ---: | ---: | ---: |
| HTTP | fixed | 1,142 | 1,149 | 117.0 | 10.61 |
| HTTP | rolling | 2,322 | 2,340 | 197.4 | 15.06 |
| HTTP | peer | 1,051 | 1,405 | 706.8 | 31.75 |
| HTTPS | fixed | 1,385 | 1,453 | 299.4 | 20.78 |
| HTTPS | rolling | 1,829 | 1,912 | 206.3 | 19.76 |
| HTTPS | peer | 1,047 | 1,289 | 713.4 | 36.21 |

| Rolling vs. | Successes/s | Active successes/s | Peak tree PSS |
| --- | ---: | ---: | ---: |
| HTTP fixed | 2.046 (6/6) | 2.050 (6/6) | 1.423 (0/6) |
| HTTP peer | 2.188 (6/6) | 1.652 (5/6) | 0.476 (6/6) |
| HTTPS fixed | 1.523 (5/6) | 1.503 (5/6) | 0.946 (6/6) |
| HTTPS peer | 1.719 (5/6) | 1.444 (5/6) | 0.546 (6/6) |

For HTTP, rolling used more CPU time and peak memory than fixed scheduling, even though it finished sooner. Over HTTPS, fixed scheduling won one round. The peer writes compact JSONL while Spider includes field checks. Compare [the output checks](#workload-and-checks) before interpreting the rates.

This shared Linux worker was also building another executable and replaying saved pages. The clients took turns on the same four logical CPUs with eight request slots. Compare clients within this run. The lower median HTTP rate than in 0.51 cannot establish a regression across hosts or runs. These responses have complete bodies and retries disabled. The separate [HTTPS tests](../../scripts/rolling_secure.py) check what happens after an incomplete 429 or 503 response.

```sh
python3 -IBS benchmarks/rolling_failures/run_failures.py --verify benchmarks/rolling_failures/results55.json
```

## Measured results for 0.51

[The saved results](results.json) include each round on the same loopback workload with eight jobs. Each schedule returned the same 906 successful headings in order and recorded 94 failed visits. The Spider commands exited with status `1`. Separate journal tests resumed without sending requests for committed failures.

| Transport | Client | Successes/s | Active successes/s | CPU ms | Peak tree PSS MiB |
| --- | --- | ---: | ---: | ---: | ---: |
| HTTP | fixed | 1,180 | 1,187 | 120.0 | 10.29 |
| HTTP | rolling | 2,993 | 3,030 | 179.4 | 14.63 |
| HTTP | peer | 1,338 | 1,665 | 577.1 | 30.84 |
| HTTPS | fixed | 1,929 | 2,017 | 188.3 | 19.69 |
| HTTPS | rolling | 1,888 | 1,949 | 215.2 | 18.55 |
| HTTPS | peer | 1,102 | 1,438 | 718.3 | 35.41 |

| Rolling vs. | Successes/s | Active successes/s | Peak tree PSS |
| --- | ---: | ---: | ---: |
| HTTP fixed | 2.563 (6/6) | 2.568 (6/6) | 1.479 (0/6) |
| HTTP peer | 2.196 (6/6) | 1.779 (6/6) | 0.476 (6/6) |
| HTTPS fixed | 0.989 (2/6) | 0.984 (2/6) | 0.942 (6/6) |
| HTTPS peer | 1.826 (5/6) | 1.447 (4/6) | 0.526 (6/6) |

Use active successes per second to compare fetching after startup. Use successes per second for a one-shot command. The peer is a custom ordered client with aiohttp 3.14.5 and lxml 6.1.1. The memory column counts the HTTPS helper where applicable. Read the sampling limits below before estimating how many workers fit on your host.

## Run from the repository root

Use an idle Linux host with readable `/proc/<pid>/smaps_rollup`, OpenSSL, Python 3.11 or newer, aiohttp, lxml, a Spider build with rolling child failure support and its matching HTTPS helper. Live runs create a temporary certificate for 127.0.0.1. Both HTTPS clients verify the certificate. The helper uses pipes with `SPIDER_POOL_MEMFD=0`.

First run a 512-page smoke test. This gives the memory sampler time to find the HTTPS helper on busy hosts. It checks all three clients in both timing and memory modes over both transports and leaves no report.

```sh
runner=benchmarks/rolling_failures/run_failures.py
python3 -IB "$runner" --smoke --spider ./spider --pool ./spider-pool
```

Use a new file for each full run. The runner prints two Markdown tables and saves the raw measurements, summaries, per-transport failure lists, binary and source hashes, and runtime versions.

```sh
report=benchmarks/local-rolling-failures.json
python3 -IB "$runner" --run "$report" --spider ./spider --pool ./spider-pool
```

The synthetic tests and offline verification need only the Python standard library.

```sh
python3 -IBS benchmarks/rolling_failures/test.py
python3 -IBS "$runner" --verify "$report"
```

Expect `Verified 72 measured crawls`. Verification recomputes the wire fixture, expected output digests, failure lists, run order, measurement bounds and summaries. Only a live run checks actual requests, process exits, executable hashes, restart behavior and output bytes.

## Workload and checks

Each client gets eight jobs. Spider uses `--depth 1 --limit 1000 --stream --css h1 --keep-going --stats FILE --delay-ms 0 --retries 0`. Both Spider schedules use a window of 16 on HTTP and 64 on pooled HTTPS. Adding `--rolling` is the only change within each Spider pair. The Python peer allows up to 64 pending results, with the connector capped at eight simultaneous requests. It streams smaller JSON records in discovery order, checks robots, deduplicates URLs and writes the same status report. It implements only the behavior needed by this fixture.

The [mixed workload](../sustained_peer/run_peer.py) serves robots, the seed and 999 children over HTTP/1.1. Each 23rd child waits 12 ms and returns 503. Other children wait 1 ms. Every 19th child and the final child return 404 unless selected for 503. The fixture serves the original HTML even on errors, so extracting a failed page would yield a plausible but incorrect heading. Status and delay are deliberately correlated.

Every trial requires all of the following.

- Robots first, then the seed and exactly one visit per eligible child. Neither the duplicate fragment nor the prohibited link may generate a request.
- Exactly 906 successful headings in discovery order. The runner predicts every JSONL byte separately for Spider's checked rows and the peer's compact rows.
- Exit 1 with 1,000 attempts, 51 HTTP 404 failures, 43 HTTP 503 failures, zero pending, and the expected ordered indices, depths and statuses.
- Concurrent service within the eight-job cap. The fixture counts overlapping child waits before writes. It records nanoseconds spent at each level of concurrency.

Before measurement, each Spider schedule starts a separate 66-page journal, stops on a 503 at attempt 24 and resumes. The first resume must replay the successful prefix, retain its failures, reload robots and fetch exactly the remaining children. A second resume must reproduce the complete partial results without any requests. These checks exclude journal I/O from the timed comparison.

## Read the tables

Each transport gets one unreported full warm-up per client. All measured trials use fresh processes and a 60-second deadline. Six rounds cover every permutation of the three clients. Each round has a timing block and a separate memory block in reverse client order. The first block alternates between rounds. No measured trials are discarded.

- **Successes/s** covers startup through exit. **Active successes/s** starts when the server reads the robots request, excluding most interpreter imports and initial connection setup. Both rates count successful rows only. The attempts and failure mix stay fixed.
- **CPU ms** uses Linux `wait4` user plus system time, including reaped descendants. The raw timing rows also include the largest individual RSS high-water mark and cgroup throttling counts when available.
- **Peak tree PSS MiB** uses the largest sampled sum of proportional set sizes for the client and any HTTPS helper. The monitor waits 5 ms between reads. Reads are sequential and can miss short peaks. The fixture and monitor are excluded.
- The first table reports medians. The second divides each rolling result by the named baseline in the same round and reports the median ratio. Parentheses count rolling wins out of six pairs. Higher throughput and lower PSS win. Ties count as zero wins.

These comparisons describe one synthetic origin at one concurrency. The mixed page sizes, slow failures and output formats can all influence the measured differences.
