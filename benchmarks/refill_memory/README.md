# How much memory does a longer crawl window use?

Compare [request windows on HTTP and HTTPS](RESULTS.md) or [buffered and rolling HTTPS output](INCREMENTAL.md).

Compare two settings on one Spider build with the [aiohttp and lxml client](../field/peer_client.py). Use **peak sampled process-tree PSS** to compare the memory in use by the clients. Check the individual RSS high-water mark separately. Both measures exclude the fixture server and measurement programs.

## Run on Linux

Use a host with readable `/proc/PID/smaps_rollup`, OpenSSL and Python 3.12. For the full comparison use an optimized [Spider and HTTPS helper](../../pool/README.md#build-and-verify-the-worker) that support HTTP `--rolling` and HTTPS `--window 64`. The smoke check needs only window 16. It runs 18 pages per protocol on Spider and saves no timing data.

From the repository root, run the following commands on an idle machine. The runner binds only to IPv4 loopback, uses a temporary certificate authority for HTTPS and makes no public requests. It takes no URL argument.

```sh
work=$(mktemp -d)
python3.12 -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install aiohttp==3.14.5 lxml==6.2.1
r=benchmarks/refill_memory/measure.py
"$py" -I -B "$r" --smoke --spider ./spider --pool ./spider-pool
"$py" -I -B "$r" --run "$work/results.json" --spider ./spider --pool ./spider-pool
python3 -I -B "$r" --verify "$work/results.json"
"$py" -I -B "$r" --incremental --run "$work/incremental.json" --spider ./spider --pool ./spider-pool
python3 -I -B "$r" --verify "$work/incremental.json"
python3 -I -B benchmarks/refill_memory/test.py
```

Use a new report path each time. With Spider 0.28 or newer, pass `--incremental` to compare two HTTPS runs at window 64 with the same Python client. One Spider setting adds `--rolling`. This comparison runs 36 trials and keeps `SPIDER_POOL_MEMFD=0` for both settings.

Without `--incremental`, the default six rounds run all six orders of the three clients once on each workload and protocol, for 72 fresh processes in total plus any HTTPS helpers. Use `--rounds 12` for two cycles. The runner accepts multiples of six up to 60. There is no discarded warmup. Each trial has a 90-second deadline.

## Work per trial

Each [fixture](../bodies/fixture.py) serves robots rules, an index with links and child pages. A duplicate link with a fragment and a denied path should cause no extra requests. The small pages use the [field benchmark](../field/network.py) bodies. Medium pages add 504,000 uncompressed bytes to each child. There is no artificial server delay.

| Workload | Children | Approximate bytes per child | Requests | Output rows | Windows of 16 / 64 children |
| --- | ---: | ---: | ---: | ---: | ---: |
| Small | 960 | 8,000 | 962 | 961 | 60 / 15 |
| Medium | 256 | 512,000 | 258 | 257 | 16 / 4 |

All clients use four jobs and must make exactly four connections to the origin. The runner checks that robots and the index arrive first, each expected request arrives once and every result has the correct source, heading and success flag.

- HTTP compares `--window 16` with `--window 16 --rolling`.
- HTTPS compares `--window 16` with `--window 64`. Both use `--https-pool` with `SPIDER_POOL_MEMFD=0` to keep the response transfer mechanism fixed.
- Spider uses depth one, streaming, `--css h1`, no retries and zero client delay. It must preserve discovery order, pass the field checks and emit identical bytes across settings and rounds for each origin.
- The Python client claims the next URL when a worker is free. It writes smaller records in completion order. Its URL and heading pairs must match Spider's after sorting.

## Read the counters

The [monitor](watch.py) starts each client in a private session shared with its descendants. Each sweep reads Linux `smaps_rollup` for the client and any helper. The monitor waits 5 ms between sweeps. It scans session membership until it finds the HTTPS helper and refreshes membership every 50 ms. The monitor excludes itself. HTTP and Python each use one process. Spider over HTTPS must have at least one sample covering both the CLI and its helper.

- `tree_pss_kib` is the maximum sum of proportional set sizes in a single sweep. PSS apportions shared resident pages across the processes mapping them. A sweep can miss brief peaks because reads occur sequentially, scheduling varies and helper discovery takes time. Check `complete_samples` for coverage.
- `maxrss_kib` is Linux `wait4`'s largest individual resident high-water mark for the client or a reaped descendant. It cannot measure how much memory the CLI and helper used together. RSS counts a shared resident page in each process that maps it.
- Each raw `samples` entry contains elapsed microseconds, client PSS, summed child PSS, summed RSS and process count, in that order. All memory values use KiB. The report stores binary and source digests and installed package versions.
- The summary gives medians across rounds. `elapsed_ms` starts before spawning the client. `active_ms` starts when the server reads the robots request headers. Both end at client exit. `quota_hits` sums changes to the cgroup's CPU throttling counter during trials, or is null if unavailable. The fixture and monitor share CPU with the clients. These times include monitoring overhead and cannot predict public-site throughput.

The offline commands require only Python's standard library and the same benchmark source files. Verification checks the schedule, fixture fingerprints, counts, sample order and bounds, recomputed PSS peaks, output digest consistency and medians. Only a live run can inspect requests, output bytes and process memory. Keep the original report and its checksum to detect later edits.
