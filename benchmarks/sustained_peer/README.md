# Compare 1,000-page crawls with aiohttp and lxml

Measure how many checked headings Spider and the [Python client](../field/peer_client.py) return per second from one local origin. Compare 4 and 16 jobs on HTTP and HTTPS. Separate runs measure resident memory for each client and Spider's HTTPS helper.

[Read the 0.39 results](RESULTS.md) for throughput, memory and the effect of gaps between delayed responses.

## Run the comparison

Use an idle Linux host with readable `/proc/PID/smaps_rollup`, OpenSSL, Python 3.12, aiohttp 3.14.5, and lxml 6.2.1. Use a release build of Spider and its [matching HTTPS helper](../../pool/README.md#build-and-verify-the-worker). Run from the repository root with the Python environment active. Adjust the executable paths if necessary.

First, check both clients on 101 pages over HTTP with 4 jobs and HTTPS with 16 jobs. The smoke test saves no report.

```sh
runner=benchmarks/sustained_peer/run_peer.py
python3 -I -B "$runner" --smoke --spider ./spider --pool ./spider-pool
```

Use a new report path for the full comparison. The runner binds only to IPv4 loopback, issues a temporary TLS certificate, and keeps certificate validation enabled. Each trial has a 60-second deadline.

```sh
report=benchmarks/local-peer.json
python3 -I -B "$runner" --run "$report" --spider ./spider --pool ./spider-pool
python3 -I -B "$runner" --verify "$report"
python3 -I -B benchmarks/sustained_peer/test.py
```

Expect `Verified 128 crawls` followed by eight summaries. The last two commands use only the Python standard library. Verification checks the runner and fixture hashes, trial order, counts, expected Spider output digest, normalized URL and heading digests, sample bounds, and recalculated summaries. Only a live run can inspect the actual requests, Python output bytes, process memory, and executable files. Keep the report with its checksum and source revision.

## What each client does

Each process fetches `robots.txt`, reads the index, and follows 999 links. Both clients must skip a duplicate with a fragment and a disallowed URL. The runner requires exactly 1,001 requests and 1,000 successful rows with the correct URL and heading.

- Spider runs `crawl` with `--depth 1 --limit 1000 --stream --css h1 --window 16 --delay-ms 0 --retries 0`. It writes field checks in discovery order. HTTPS uses `--https-pool` with the regular pipe transport.
- The Python client uses aiohttp's connection pool and lxml's HTML parser. Each worker claims another URL as soon as it finishes. Python emits smaller records in completion order. The runner compares their contents after sorting.

Both clients use the same per-origin job limit. The fixtures serve uncompressed HTML over HTTP/1.1. Compare the clients **within** each workload because the two servers handle requests differently.

| Workload | HTML bytes including index | Child pages | Server behavior |
| --- | ---: | --- | --- |
| Narrow | 8,041,810 | 999 around 8 kB | The [sustained fixture](../bodies/fixture.py) adds no delay. |
| Mixed | 17,774,797 | 900 around 8 kB, 90 around 65 kB, 9 around 518 kB | The [threaded fixture](../window_tail/driver.py) waits 12 ms on every 23rd child and 1 ms on the others. |

The mixed fixture puts nested paragraphs before the heading on the larger pages. Its 43 slower children bring the requested wait to 1,472 ms before overlap. These synthetic workloads isolate one heading per page. They don't measure multi-site fairness, network performance on public sites, or general HTML extraction quality.

## Read the report

Each group runs six timing pairs, then two memory pairs. Spider goes first in even-numbered rounds starting at zero. Python goes first in odd-numbered rounds. Each trial starts a fresh process. The report keeps every trial, including any that experienced CPU throttling.

- `pps` includes startup and shutdown. `active_pps` starts when the server reads the robots request, excluding Python imports and the initial connection setup. Both end at process exit. Compare both rates to see how much startup affects the result.
- The timing summaries use medians. `spider_over_peer_active_pps` and `spider_over_peer_pps` give the median of the six within-pair rate ratios. A ratio above 1 favors Spider. `faster` counts pairs in which Spider finished more pages per second. `quota_hits` sums cgroup CPU throttling events during trials, or is null when unavailable.
- `connections` counts distinct client addresses and ports over the entire crawl. Replacing connections can raise that number above the job limit. Only the mixed server measures overlap. It checks the delay of every child and rejects more simultaneous waits than jobs. Entry `n` of `service_ns` records nanoseconds with `n` simultaneous waits between the first and last child waits. `peak_service` reports the highest overlap and `busy_fraction` the share of available job time in those waits. These intervals exclude writes, TLS setup, and client processing.
- `client_rss_kib` and `pool_rss_kib` report median sampled peaks of resident set size for the main process and optional helper. The peaks can occur at different times. Shared pages count in both processes. Use `tree_pss_kib` to compare the peak sum of proportional set sizes in one sweep, which apportions shared pages.
- Each memory sample stores elapsed microseconds, main RSS, helper RSS, and combined PSS. The three sizes use KiB. The monitor waits 5 ms between sweeps. Reads happen in sequence and can miss brief peaks. Check `complete_samples` for the number of sweeps covering every client process. The timing runs also report Linux `wait4_rss_kib`, the largest individual high-water mark across the client and reaped descendants.
