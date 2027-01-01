# Choose a rolling HTTPS window

Compare Spider windows of 4, 16, and 64 with the [aiohttp and lxml client](../field/peer_client.py) at four concurrent requests. The largest window reaches the 32 MiB allowance with 64 children of exactly 512 KiB. With 1.8 MiB children, choose 4 or 16 to finish this crawl.

## Results on 64 child pages

Start with a window of 16 for pages of unknown size. It finished every workload. With 1.8 MiB pages, that setting took 337 ms against 706 ms for Python. The four-page window took 428 ms. The 64-page window stopped after 17 output rows, including the seed.

The [0.43 measurements](results.json) use aiohttp 3.14.5 and lxml 6.2.1 as the peer on Linux x86-64 with Python 3.12.14. Each process started fresh. The observer recorded no CPU quota hits. These results apply to heading extraction over loopback. They don't predict throughput on a remote origin or compare long-lived Python sessions.

| Child | Client | First ms | Child ms | Wall ms | Pages/s | Steady/s | Peak PSS MiB | Wall vs. peer | Steady vs. peer |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 KiB | rolling4 | 17.13 | 20.09 | 34.06 | 1908.30 | 5345.70 | 12.99 | 7.98 (8/8) | 1.73 (8/8) |
| 8 KiB | rolling16 | 14.50 | 17.37 | 28.40 | 2288.40 | 7209.57 | 13.06 | 9.07 (8/8) | 2.06 (8/8) |
| 8 KiB | rolling64 | 13.62 | 17.90 | 28.50 | 2281.47 | 7194.37 | 13.60 | 8.86 (8/8) | 2.53 (8/8) |
| 8 KiB | peer | 192.07 | 193.34 | 259.20 | 250.93 | 3000.61 | 30.83 | — | — |
| 512 KiB | rolling4 | 18.39 | 25.79 | 112.69 | 577.45 | 843.59 | 17.02 | 4.06 (8/8) | 1.72 (8/8) |
| 512 KiB | rolling16 | 14.73 | 20.61 | 87.77 | 742.75 | 1079.24 | 17.41 | 4.40 (7/8) | 2.03 (7/8) |
| 512 KiB | rolling64 | 15.11 | 22.62 | 87.06 | 757.73 | 1073.56 | 17.09 | 5.13 (8/8) | 2.82 (7/8) |
| 512 KiB | peer | 173.44 | 189.43 | 389.50 | 167.55 | 489.67 | 37.08 | — | — |
| 1.8 MiB | rolling4 | 16.03 | 35.53 | 428.06 | 151.92 | 163.32 | 31.01 | 1.83 (6/6) | 1.19 (4/6) |
| 1.8 MiB | rolling16 | 17.45 | 36.97 | 337.04 | 193.05 | 212.67 | 30.83 | 2.22 (6/6) | 1.46 (5/6) |
| 1.8 MiB | rolling64 (exit 2, 17 rows) | — | — | — | — | — | — | — | — |
| 1.8 MiB | peer | 194.36 | 240.57 | 706.36 | 92.04 | 157.08 | 46.24 | — | — |

Spider won 59 of 60 paired wall-time comparisons and 55 of 60 comparisons from the first child to the last. At 512 KiB the 16-page window lost one timing round on both measures. On 1.8 MiB pages the four-page window lost two of six steady-rate comparisons. At each size the median sampled peak PSS was lower for Spider. Each memory result comes from just two runs.

## What changes on one CPU?

The [0.44 repeat](repeat.json) ran Spider, the matching HTTPS helper, the Python client, the observer and the loopback origin on the same logical CPU. Both clients still had four request slots. Use the paired results within this run. The 0.43 measurements above allowed more CPUs, so the two tables cannot establish a version speedup.

Spider finished sooner in 60 of 60 timing pairs. It had a higher steady output rate in 60 of 60. The sampler recorded CPU quota events in 0 of the 104 complete crawls. The oversized window stopped with `CrawlError.Limit` after 18 rows, including the seed.

| Child | Client | First ms | Child ms | Wall ms | Pages/s | Steady/s | Peak PSS MiB | Wall vs. peer | Steady vs. peer |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 KiB | rolling4 | 18.86 | 23.81 | 38.81 | 1675.06 | 4252.55 | 12.69 | 7.73 (8/8) | 2.26 (8/8) |
| 8 KiB | rolling16 | 16.04 | 20.70 | 37.05 | 1754.36 | 4179.74 | 13.00 | 8.32 (8/8) | 2.16 (8/8) |
| 8 KiB | rolling64 | 18.67 | 24.15 | 42.48 | 1530.07 | 4421.71 | 13.20 | 7.16 (8/8) | 2.44 (8/8) |
| 8 KiB | peer | 202.36 | 206.65 | 296.81 | 219.12 | 1870.00 | 30.53 | — | — |
| 512 KiB | rolling4 | 19.08 | 32.14 | 112.87 | 575.89 | 834.15 | 16.71 | 4.50 (8/8) | 2.59 (8/8) |
| 512 KiB | rolling16 | 19.01 | 32.04 | 110.22 | 590.10 | 846.29 | 17.37 | 4.19 (8/8) | 2.47 (8/8) |
| 512 KiB | rolling64 | 19.16 | 33.49 | 114.46 | 567.89 | 813.24 | 18.43 | 4.12 (8/8) | 2.45 (8/8) |
| 512 KiB | peer | 193.45 | 206.86 | 487.51 | 133.33 | 330.03 | 37.03 | — | — |
| 1.8 MiB | rolling4 | 17.36 | 45.22 | 347.95 | 186.81 | 211.64 | 30.85 | 2.66 (6/6) | 1.84 (6/6) |
| 1.8 MiB | rolling16 | 17.69 | 42.49 | 356.63 | 182.27 | 206.77 | 32.79 | 2.36 (6/6) | 1.61 (6/6) |
| 1.8 MiB | rolling64 (exit 2, 18 rows) | — | — | — | — | — | — | — | — |
| 1.8 MiB | peer | 194.99 | 248.59 | 878.53 | 73.99 | 118.31 | 46.71 | — | — |

For 1.8 MiB pages on this host, the four-page window used less memory and finished about 9 ms sooner than the 16-page window. A window of 16 delivered its first child about 3 ms sooner. On 8 KiB and 512 KiB pages, 16 had the lowest median wall time. Peak PSS was lower for Spider on each completed workload. Two samples per setting give limited evidence about memory peaks.

The [first one-CPU run](contended.json) shared the host with a compiler. The cgroup recorded throttling during 58 of 104 complete crawls. Spider won 60 of 60 wall comparisons and 57 of 60 steady comparisons in that run. The limit probe returned 17 rows in the first run and 18 in the repeat. Both include the seed. The number of rows depends on which requests finish before the limit is detected. Only a prefix in discovery order can be delivered. We repeated the comparison after compilation because other work could distort timing.

## Run the comparison

Use an idle Linux host with OpenSSL, readable `/proc/*/smaps_rollup`, Python 3.12, aiohttp 3.14.5, and lxml 6.2.1. Build the Spider version you want to measure and its [matching HTTPS helper](../../pool/README.md#build-and-verify-the-worker). Run these commands from the repository root. The smoke check runs each client twice with 8 KiB children and writes no report.

```sh
runner=benchmarks/small_rolling/run_small.py
python3 -IB "$runner" --smoke --spider ./spider --pool ./spider-pool
```

For a full run, choose a new report path. Allow about 1 to 3 minutes as a planning estimate. The runner starts 105 client processes and serves about 4 GiB of HTML over loopback. Each measured process has a 60-second deadline. The server shares a paragraph across responses in memory. Only the JSON report persists after the temporary TLS files are removed.

```sh
report=benchmarks/local-small-rolling.json
python3 -IB "$runner" --run "$report" --spider ./spider --pool ./spider-pool
```

To reproduce the one-CPU setup with 0.44, pin the entire command to a logical CPU available to your process. Both recorded runs used CPU 3. Choose a fresh report path.

```sh
taskset -c 3 python3 -IB "$runner" --run benchmarks/local-one-cpu.json \
  --spider ./spider --pool ./spider-pool
```

Run the synthetic tests or check an existing report with the Python standard library.

```sh
python3 -IBS benchmarks/small_rolling/test.py
python3 -IBS benchmarks/small_rolling/run_small.py --verify "$report"
python3 -IBS benchmarks/small_rolling/run_small.py --verify benchmarks/small_rolling/contended.json
python3 -IBS benchmarks/small_rolling/run_small.py --verify benchmarks/small_rolling/repeat.json
```

Expect `Verified 104 complete crawls and one over-budget probe` and a table. Verification regenerates the response manifest and output hashes, checks the trial order, requests, counters, and sample bounds, and recomputes the table. Keep the source revision with the report. The live runner checks the executables before and after the run. The offline verifier checks the recorded build identifiers and cannot authenticate the original measurements.

## Read the results

Each fresh process reads robots rules and a seed, then fetches 64 children over verified HTTP/1.1 on IPv4 loopback. Children contain an uncompressed paragraph followed by a unique heading. Each body is 8,192, 524,288, or 1,887,437 bytes. The fixture adds no delay. Both clients use four connections, skip a duplicate and a denied URL, and stream a result for every allowed page.

Spider uses `--depth 1 --limit 65 --stream --css h1 --jobs 4 --delay-ms 0 --retries 0 --rolling` and the regular pipe transport. Spider emits checked records in discovery order. Python emits smaller records in completion order. The runner requires exit 0, exactly 66 requests, and 65 matching URL and heading pairs. It checks every output byte against the expected format and order for that client.

The [mixed benchmark](../mixed_rolling/README.md) supplies the four-client schedule. The 8 KiB and 512 KiB workloads each use eight timing rounds. For the three clients that finish at 1.8 MiB, six rounds cover every order. Each case appears twice in each position and follows each other case twice within rounds.

- **First ms** and **Child ms** measure the time from launch to the first complete seed and child lines at the output pipe. Lines in one read share a timestamp.
- **Wall ms** measures launch through exit. **Pages/s** divides all 65 rows by that time, including runtime startup, TLS, extraction, and shutdown. **Steady/s** divides the remaining 63 children by the time from the first child line to the last. A short run can make this rate sensitive to output buffering.
- **Peak PSS MiB** is the median of two separate memory runs in opposite orders. The [Linux sampler](../refill_memory/watch.py) sums proportional set size across the client and its descendants at each sample, including Spider's helper. It waits 5 ms between samples. On a busy process table, scanning every PID took longer than a small crawl. The [observer](observe.py) records the helper PID with a shell that immediately replaces itself with the helper, then checks the session and executable before counting the process. It checks membership every 50 ms after detecting the helper. Only memory runs use the wrapper. Each Spider run requires at least one joint sample. Short peaks can fall between reads. The fixture and observer run outside the measured tree.
- **Wall vs. peer** and **Steady vs. peer** show median within-round speed ratios. Values above 1 favor Spider. Parentheses count Spider wins and total rounds. The table uses medians for the individual client metrics. Raw trials include CPU time and cgroup throttling counts when available.

## Check the window limit

The [rolling HTTPS limits](../../docs/rolling.md#read-https-pages-as-they-arrive) apply to all bodies in a window, including pages already emitted. At 1,887,437 bytes each, 17 full children fit within 32 MiB. The eighteenth exceeds both the uncompressed wire and decoded budgets.

The runner checks window 64 once on this workload, outside the timed and sampled rounds. It requires exit 2 and verifies the ordered output prefix and the requests admitted around the limit. In 0.43 the helper closed the pipe and Spider reported `CrawlError.Transport`. The matching 0.44 helper sends a limit frame. Spider reports `CrawlError.Limit` and still exits with code 2. The [wire budget regression test](../../scripts/rolling_budget.py) checks that a disconnected helper still produces `CrawlError.Transport`. Either a single oversize page or an exhausted window can produce a limit error. The table omits rates, ratios, and memory figures for this incomplete crawl.
