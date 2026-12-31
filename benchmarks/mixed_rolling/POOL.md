# Compare two HTTPS helpers on the same Spider build

Use this loopback check to see whether a change to the HTTPS helper affects connection reuse, throughput or CPU cost. It reuses the [mixed workload](README.md) and the original timer. Each crawl starts a fresh Spider process and its own helper. It makes 1,001 requests for robots, the index and 999 children, then returns 1,000 headings in discovery order. No public site or Python peer client participates.

## What changed in 0.40

Each helper could already open up to 16 connections. When Spider removed completed handles, libcurl could shrink the pool of idle connections. Setting `CURLMOPT_MAXCONNECTS` to 16 let the helper reuse all 16 connections across windows. This change leaves the limit on simultaneous requests intact.

On a single local origin, the earlier helper opened **199 connections** in each fixed-window run. The updated helper opened **16**. The paired full rate increased by 28.6% with that schedule. The rolling schedule saw a smaller improvement, with five wins in eight pairs. These figures cover eight rounds on this machine. They do not predict how long a remote server will keep its connections open.

| Schedule | Helper | Connections × runs | Pages/s | Active pages/s | CPU ms | Quota hits |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| fixed16 | before | 199 × 8 | 985 | 1,010 | 596.4 | 0 |
| fixed16 | after | 16 × 8 | 1,251 | 1,283 | 259.6 | 0 |
| rolling64 | before | 61 × 1, 62 × 5, 63 × 2 | 2,055 | 2,135 | 356.4 | 0 |
| rolling64 | after | 16 × 8 | 2,186 | 2,262 | 265.0 | 0 |

| After / before | Rate | Wins | Active rate | Active wins | CPU |
| --- | ---: | ---: | ---: | ---: | ---: |
| fixed16 | 1.286 | 8/8 | 1.282 | 8/8 | 0.431 |
| rolling64 | 1.138 | 5/8 | 1.098 | 5/8 | 0.759 |

The [32-crawl report](reuse.json) used Linux x86-64, libcurl 8.14.1, GCC 14.2 and the same release build of Spider 0.40.0 for both helpers. To isolate the change, compile [the earlier helper](https://github.com/mstuart/blood-spider/blob/83819c8/pool/main.c) and [the updated helper](https://github.com/mstuart/blood-spider/blob/c93134c/pool/main.c) with the same flags. Both revisions are in the 0.40 history.

```sh
for rev in 83819c8 c93134c
do
  git show "$rev:pool/main.c" > "pool-$rev.c"
  cc -std=c11 -O2 -Wall -Wextra -Werror "pool-$rev.c" -lcurl -o "pool-$rev"
done
python3 -IB benchmarks/mixed_rolling/compare_pool.py --run local-reuse.json \
  --spider ./spider --before ./pool-83819c8 --after ./pool-c93134c
```

## Run on Linux

Use an idle machine with Python 3.12, OpenSSL, a release build of Spider, and two distinct [helper builds](../../pool/README.md#build-and-verify-the-worker). Use the same compiler, flags and libcurl for both helpers. Record their source revisions and the libcurl version alongside the report. From the repository root, set the executable paths and run the short check first.

```sh
runner=benchmarks/mixed_rolling/compare_pool.py
before=./spider-pool-before
after=./spider-pool-after
python3 -IB "$runner" --smoke --spider ./spider --before "$before" --after "$after"
```

The smoke check runs each combination on 101 pages and writes no report. For all 32 crawls, choose a new output file. The runner refuses overwrites.

```sh
report=benchmarks/local-pool.json
python3 -IB "$runner" --run "$report" --spider ./spider --before "$before" --after "$after"
```

The following checks need only the Python standard library and the repository files. The first uses synthetic measurements. The second verifies the saved report and prints both tables.

```sh
python3 -IB benchmarks/mixed_rolling/test_pool.py
python3 -IB "$runner" --verify "$report"
```

## Read the results

Both schedules use 16 jobs, verified HTTPS over HTTP/1.1, zero delay and retries, and ordinary pipe transfers. The fixed schedule uses `--window 16`. The rolling schedule uses `--window 64 --rolling`. Each schedule gets one adjacent pair of runs per round for eight rounds. Helper order reverses every round and schedule order reverses every two rounds. Each combination appears twice in each position.

- **Connections × runs** counts distinct client addresses and ports observed by the origin in each crawl. For example, `16 × 8` means all eight crawls used 16 connections each. The count covers the entire crawl and can exceed the job limit.
- **Pages/s**, **active pages/s** and **CPU ms** are medians. The full rate includes startup through exit. Active time starts when the server observes the robots request. CPU time includes Spider and its reaped helper. Quota hits sum the observed cgroup throttling events. A dash means a counter was unavailable.
- **After / before** shows the median of the eight within-round ratios for each metric. Higher rates and lower CPU time favor the second helper. A win requires a strictly higher rate. All rounds count.

Verification checks the fixture and runner hashes, distinct binary digests, trial order, response counts, output digests, service intervals and recomputed summaries. Only the live runner checks the actual executables, requests and output bytes. The results describe this loopback workload and the installed libcurl build.
