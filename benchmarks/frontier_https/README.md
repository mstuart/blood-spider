# Compare HTTPS connections across frontier batches

Measure how reusing an HTTPS helper affects [local frontier work](../../docs/frontier.md) at 4 and 16 jobs. Both CLIs process 1,024 distinct pages from the same loopback origin with the same helper. The earlier CLI starts a helper for every lease. The newer CLI keeps one helper for consecutive successful leases on that origin.

## What changed in 0.41

On this local site, 0.41 finished sooner in all 16 pairs and reduced worker CPU time in every pair. Both builds exported exactly the same 1,024 records in each run. The preflight saw 256 helper starts at four jobs and 64 at sixteen jobs with 0.40. Both dropped to one with 0.41.

| Jobs | Median wall time, 0.40 → 0.41 | Paired speedup | Median worker CPU, 0.40 → 0.41 | Median accepted connections, 0.40 → 0.41 |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 6.977 s → 2.309 s | 2.85× | 5.431 s → 1.001 s | 1,024 → 4 |
| 16 | 2.649 s → 0.765 s | 3.41× | 2.260 s → 0.373 s | 1,024 → 16 |

The [measurements](results.json) include eight pairs per job count. Speedup is the median of the within-pair ratios. It can differ from the ratio of the two median times. Neither the four preflights nor the 32 timed runs left failed, pending or leased work. The host reported zero CPU quota throttles during timing.

The comparison used the [0.40 CLI](https://github.com/mstuart/blood-spider/tree/58dd85f) and the [0.41 CLI](https://github.com/mstuart/blood-spider/tree/c45a8f9), both with the 0.41 helper. It measures a single site that allows persistent connections and serves tiny responses. A worker that frequently switches sites will close its helper more often. These results do not predict how much time connection reuse saves on a remote server.

Verify the recorded trials without a network connection.

```sh
python3 -IBS benchmarks/frontier_https/run.py --verify benchmarks/frontier_https/results.json
```

## Run the comparison

Use an idle Linux host with Python 3.12, the `openssl` command, and an executable temporary directory on a local filesystem. Build both [Spider CLIs](../../README.md#build-and-run) in release mode and [build the helper](../../pool/README.md#build-and-verify-the-worker) once. Keep the compiler settings and linked libraries consistent. From the repository root, set the paths to your binaries and run a 32-page smoke test.

```sh
runner=benchmarks/frontier_https/run.py
before=/path/to/previous/spider
after=./spider
pool=./spider-pool
python3 -I -B "$runner" --before "$before" --after "$after" --pool "$pool" --smoke
```

Expect four preflight records and four timed records on standard error. The smoke test writes no report. For the full comparison, choose a new file and keep the report with the build revisions.

```sh
report=benchmarks/local-frontier-https.json
python3 -I -B "$runner" --before "$before" --after "$after" --pool "$pool" --run "$report"
python3 -I -B "$runner" --verify "$report"
python3 -I -B benchmarks/frontier_https/test.py
```

The runner prints the summary after validating all 32 timed runs. The offline verifier checks the runner and fixture hashes, order, counts, expected export digests, timing bounds, and summary. It uses the original runner and pool test hashes only for a byte-for-byte copy of the published 0.41 report. New reports must match the current sources. Only live runs check the executables, HTTP requests, database, and actual output.

## What the runner checks

Each run starts with a fresh SQLite queue. The [HTTP/1.1 fixture](../../scripts/https.py) serves a private TLS certificate and an uncompressed HTML title containing each page's path. Spider trusts the temporary certificate authority. The client search path excludes the curl command.

The worker uses `--limit 1024 --css title --delay-ms 0 --retries 0 --robots-ttl-ms 0`. The server must receive one robots request before each batch, then every page in that batch exactly once. Four jobs require 256 leases and 16 jobs require 64. The runner checks both the initial queue and the work summary. After the worker exits, it reopens SQLite read-only, runs `PRAGMA quick_check`, and checks every task's state and lease ticket. Separate `status` and `export` commands must show no pending, leased, or failed tasks and match the full expected JSON Lines output byte for byte.

Each CLI runs one full preflight per job count through a shell wrapper that records helper starts. The earlier CLI must start one helper per lease and the newer CLI must start one per run. Timed runs use the helper directly. A fixed seed shuffles the order of each pair and the job counts. Each CLI goes first four times per job count, and each job count goes first in four of the eight rounds.

## Interpret the measurements

The summary shows each CLI's median and the median of the eight paired ratios. A `paired_before_over_after` above 1 favors the newer CLI. `after_wins` counts pairs where its measurement was lower.

- `wall_ms` covers the entire `frontier work` command through exit, including SQLite leases and commits. Enqueue, status, export, and verification run outside the timer.
- `cpu_ms` adds Linux user and system CPU time for the CLI and the descendants it reaps, including the helper. The Python server runs in the parent process. `quota_hits` counts cgroup CPU throttles across the timed phase when available.
- `tls_accepts` counts sockets accepted by the TLS listener, including connections that might close before a GET. TLS handshakes occur after acceptance.
- `robots_to_last_get_ms` sums the intervals from the server reading each robots GET to reading the last page GET in that lease. These intervals exclude database work, helper startup, and the initial connection for each new helper. The remaining wall time also includes response processing and shutdown, so it cannot isolate storage costs.

Filesystem latency can hide changes in network time. To check sensitivity to storage, repeat the entire comparison with `TMPDIR` pointing to another executable local filesystem and use a new report path. Keep the comparisons separate. These small pages exercise connection setup and reuse on loopback. Results can differ with network latency, larger pages, origin switches, or servers that close connections.
