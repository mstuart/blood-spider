# How slow responses affect request windows

For newer results, [compare rolling HTTP and larger HTTPS windows in 0.27](../refill_memory/RESULTS.md).

A Spider 0.25 prototype with four jobs and a 16-page window finished all 24 paired crawls sooner than an aiohttp and lxml client. The server saw a different pattern. When four of 64 children were slow, the Python client kept more connections busy and finished serving the children sooner in all 12 pairs.

Use the **elapsed time** to estimate the cost of launching a fresh process for this crawl. Use the **service span** to see how long the server spent on the child requests, including idle gaps. Neither measurement predicts throughput on a public site or for a long-lived client.

## Process elapsed time

Each cell gives the median of six trials in milliseconds, from launching the client through reading its output and waiting for it to exit. This includes Python imports or HTTPS worker startup, the first connection, robots, the index, parsing and shutdown.

| Protocol and delay | Spider, window 4 | Spider, window 16 | aiohttp and lxml |
| --- | ---: | ---: | ---: |
| HTTP, uniform | 188.25 | 168.35 | 708.34 |
| HTTP, four slow | 457.41 | 364.73 | 784.99 |
| HTTPS, uniform | 201.54 | 191.19 | 685.39 |
| HTTPS, four slow | 488.69 | 379.08 | 742.36 |

When four responses were slow, window 16 beat window 4 in five of six pairs on each protocol. This comparison holds the executable and job count fixed. On uniform HTTPS the windows split the six pairs evenly.

## Service span

Each cell gives the median span in milliseconds, from the first child handler starting through the last child's response becoming ready to write. This includes gaps between requests, any new connection setup during the span and client work that delays subsequent requests. It excludes startup, robots, the index, the last response write and final client processing. The difference between the two clocks includes more than startup.

| Protocol and delay | Spider, window 4 | Spider, window 16 | aiohttp and lxml |
| --- | ---: | ---: | ---: |
| HTTP, uniform | 179.97 | 160.35 | 162.47 |
| HTTP, four slow | 447.48 | 338.84 | 202.75 |
| HTTPS, uniform | 170.35 | 166.60 | 168.77 |
| HTTPS, four slow | 460.82 | 342.36 | 228.12 |

With uniform delays, window 16 and the Python client had similar service spans. With four slow responses the median paired ratio of window 16 to Python was **1.68 on HTTP** and **1.52 on HTTPS**. For each round, subtract the Python span from Spider's and compare that difference across delay profiles. The median increase with four slow responses was 161.45 ms on HTTP and 130.12 ms on HTTPS. The increase was positive in all six rounds on each protocol.

Why can that happen? With four jobs, Spider can replace a completed request with another in the same window. It waits for all 16 replies before starting the next window. The [Python client](../field/peer_client.py) assigns the next URL whenever a worker becomes available. To check whether the difference appears in the server trace, the runner counts each boundary after child 16, 32 or 48 where a later child starts before every earlier response is ready. On each protocol with four slow responses, Python crossed all 18 boundaries over six rounds. Spider crossed none.

The server measured how much of its four available request slots it used by dividing the sum of child service durations by four times the service span. With four slow responses, median utilization was 43.20% for window 16 and 72.98% for Python on HTTP. On HTTPS it was 42.97% and 65.35%. Transport, client processing and host scheduling also affect utilization. A larger window can hold more response bodies and delay ordered output. This test did not measure memory or time to the first row. See the [separate HTTPS memory measurements](../poolstore/).

## What ran

The [72 samples](results.json) come from a local 0.25.0 prototype at [413ab3a](https://github.com/mstuart/blood-spider/commit/413ab3af42ce7632e9600167c3bd4ad3cbdac720), before the final API and lint cleanup at [711451a](https://github.com/mstuart/blood-spider/commit/711451a7babd9b41b6e600c7cbec681e8f41881e). The file records SHA-256 digests for both executables, the original driver, the fixture sources and the peer client. [The exact measured driver](original.py.txt) is stored as text for provenance. It refers to the original checkout layout. Use the [portable runner](run.py) below to repeat the comparison.

- Both clients used HTTP/1.1 on IPv4 loopback with four connections and peak concurrency of four in every measured run. HTTPS verified a temporary local certificate. Spider used the HTTPS helper with memory-backed transfer disabled. HTTP used Spider's native client.
- Each process fetched robots, the index, and 64 child pages, for 66 requests and 65 correct headings. The [fixture](../bodies/fixture.py) included a denied path and a duplicate fragment link. The driver checked request coverage and initial order, every URL, heading and success flag, Spider's discovery order and field checks, and identical Spider output bytes across configurations on each protocol. Python wrote smaller records in completion order. Per-run output digests include the temporary port.
- Spider used depth one, streaming, no retries and zero client delay. Uniform service requested 9 ms of sleep per child. Sparse delays requested 99 ms on four children and 3 ms on the other 60. Both profiles requested 576 ms in total. Python 3.12 shuffled the sparse delays with seed 2600 plus the zero-based round. Every client saw the same placement in both protocols for a given round.
- The runner discarded one uniform warmup per client configuration and protocol. The six measured rounds used all permutations of the three clients, alternating which delay profile ran first. Each trial launched a fresh process. Timing varied on the shared host. For example, window 16 took 156–420 ms on uniform HTTP. No measured run recorded CPU quota throttling. Other work can still compete for CPU.

## Verify offline

Run from the repository root with Python 3.12. These commands need no binaries, server, network connection or third-party Python packages.

```sh
python3 -I -B benchmarks/window_tail/run.py --verify
python3 -I -B benchmarks/window_tail/test.py
```

Expect `Verified 72 crawls`. The verifier checks the archive digest, original driver, peer and fixture inputs. It recreates schedules, checks counters and output digest consistency, and recomputes timings, overlap counts and summaries. Each `spans_us` entry gives a child's start and ready times in discovery order, relative to the first child handler. The verifier allows for truncation to microseconds. Only a live run can check the actual response bodies and extracted rows.

## Repeat locally

Use Python 3.12, OpenSSL and trusted [CLI and helper builds](../../pool/README.md#build-and-verify-the-worker). The recorded client used Python 3.12.14, aiohttp 3.14.5 and lxml 6.2.1. To test the same revision, build both executables from 413ab3a in a separate checkout and point the portable runner at them.

```sh
python3.12 -m venv /tmp/window-peer
p=/tmp/window-peer/bin/python
"$p" -m pip install aiohttp==3.14.5 lxml==6.2.1
"$p" -I -B benchmarks/window_tail/run.py --smoke --spider ./spider --pool ./spider-pool
"$p" -I -B benchmarks/window_tail/run.py --run --spider ./spider --pool ./spider-pool > local.json
"$p" -I -B benchmarks/window_tail/run.py --verify local.json
```

The smoke check exercises a slow first child and verifies the HTTPS connection. It does not produce a timing report. The live driver caps each process at 20 seconds. Verification of a local result checks the recorded data without requiring the historical binary hashes.

### Optional future comparisons

These modes require builds that implement the named options. Neither mode contributed to the 0.25 archive. Each command below compares two settings on one executable and keeps the same four-job Python client. The crossing count always uses boundaries at 16, 32 and 48.

- For HTTP with support for `--rolling`, compare window 16 with and without that flag. This mode needs no HTTPS helper.
- For HTTPS with support for a 64-page window in both the CLI and helper, compare windows 16 and 64.

```sh
"$p" -I -B benchmarks/window_tail/run.py --run --rolling --spider ./spider > rolling.json
"$p" -I -B benchmarks/window_tail/run.py --verify rolling.json
"$p" -I -B benchmarks/window_tail/run.py --run --https-only --https-window 64 \
  --spider ./spider --pool ./spider-pool > wider.json
"$p" -I -B benchmarks/window_tail/run.py --verify wider.json
```
