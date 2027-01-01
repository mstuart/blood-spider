# Measure SQLite connection reuse in a local frontier

Use this comparison to check whether keeping one SQLite connection open across [frontier leases](../../docs/frontier.md) changes wall time, CPU time, or peak memory. Both builds use the same HTTPS helper and the same loopback site. The [earlier HTTPS benchmark](../frontier_https/README.md) supplies the server, workload, and trial order.

## Results on 1,024 pages

In [16 timed pairs](results.json), Spider 0.43 finished sooner and used less CPU in every pair than 0.42. Its peak resident memory was higher in every pair. Both builds used the same HTTPS helper, opened the same number of TLS connections and exported the same rows in order. The table gives medians across eight pairs at each job count.

| Jobs | Wall time, 0.42 → 0.43 | Median paired speedup | CPU, 0.42 → 0.43 | Peak RSS, 0.42 → 0.43 |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 2,210 → 920 ms | 2.34× | 989 → 497 ms | 10,134 → 10,756 KiB |
| 16 | 720 → 396 ms | 1.77× | 355 → 235 ms | 10,266 → 10,512 KiB |

In separate traced runs, the writer opened the database once per crawl, down from 512 times at four jobs and 128 times at 16. The number of WAL syncs fell from 1,537 to 518 and from 385 to 130. The 0.43 writer keeps its handle between leases. It still commits each claim and completion separately.

These measurements used release builds on Linux x86-64, a four-CPU quota and an overlay filesystem for `/tmp`. We observed no CPU throttling during timing. The server ran on the same host. Storage latency and network time can change both the size of the gain and the best job count. The two releases also differ outside the queue. Use the traced counts to check the mechanism and the times to compare complete workers.

## Run the comparison

Use an idle Linux host with Python 3.12, `openssl`, `strace` with `-yy` support, and permission to trace your own child process. Choose an executable temporary directory on a local filesystem. SQLite sync latency depends on the storage device, filesystem, and mount options. Record those details with the build revisions.

[Build the CLI](../../README.md#build-and-run) once before the writer change and once after it, using the same release settings and SQLite library. Both builds must support HTTPS helper reuse. [Build the helper](../../pool/README.md#build-and-verify-the-worker) once. From the repository root, replace the paths and run a 32-page smoke test.

```sh
runner=benchmarks/frontier_store/run.py
before=/path/to/previous/spider
after=./spider
pool=./spider-pool
python3 -IBS "$runner" --before "$before" --after "$after" --pool "$pool" --smoke
```

Expect four preflight records and four timed records on standard error. The smoke test allows the same binary on both sides and writes no report. A full comparison requires different builds and a new output path.

```sh
report=benchmarks/local-frontier-store.json
python3 -IBS "$runner" --before "$before" --after "$after" --pool "$pool" --run "$report"
python3 -IBS "$runner" --verify "$report"
python3 -IBS benchmarks/frontier_store/test.py
```

The report contains the individual runs, executable hashes, CLI versions, host details, and summary. The last two commands use only Python's standard library and the checkout. The verifier checks the protocol, trial order, recorded counters, expected export digests, and summary. Only a live comparison inspects the processes, traffic, database, and exported bytes.

## Check the queue and network

Each run starts with 1,024 distinct URLs in a fresh SQLite queue. Spider extracts the title of each page with `--css title --delay-ms 0 --retries 0 --robots-ttl-ms 0`. At 4 jobs it takes 256 leases. At 16 jobs it takes 64.

Every lease must issue one robots request followed by the expected pages exactly once. The server must accept exactly 4 or 16 TLS connections over the entire run, matching the job count. A wrapper counts helper starts during each preflight. Both builds must start exactly one helper per run.

After `frontier work` exits, the driver reopens the database read-only, runs `PRAGMA quick_check`, and checks the origin and every task's state and ticket. A separate `status` command must show all pages succeeded with no pending, failed, or leased tasks. The complete JSON Lines export must match the expected rows byte for byte, including their order.

## Check writes and durability

Both builds must keep write-ahead logging (WAL) enabled and use `synchronous=FULL`. A lease commits before the network request. Its completion commits in a separate transaction. SQLite can sync the WAL at each commit and copy the changes to the main database later during a checkpoint. Closing the last connection can trigger a checkpoint, so keeping the connection open can reduce main database writes.

For each build and job count, the driver traces only the local `frontier work` process in a separate preflight. Compare `db_opens` across builds to check whether the worker reopens `frontier.db` for each write. The trace counts writable `openat` calls and successful `fsync` and `fdatasync` calls by file. The driver requires at least two WAL syncs per lease in total and at least one main database sync. WAL creation and checkpointing can add syncs.

The driver checks WAL mode before and after each run. SQLite's synchronous setting belongs to the writer connection. Confirm it in both builds. A second connection cannot read that setting from the writer. Aggregate sync counts cannot establish the timing of each commit or prove recovery after power loss.

## Read the results

The 32 timed runs use the helper directly without tracing. At each job count, the runner measures eight pairs, with each build going first four times. Each job count leads four rounds. The summary shows medians for each build. A `paired_before_over_after` above 1 means the median within-pair ratio favors the new build. `after_wins` counts pairs in which the new build measured lower.

- `wall_ms` covers `frontier work` from process launch through exit, including final checkpointing. Enqueue, status, export, and verification run outside the timer.
- `cpu_ms` combines user and system time from Linux `wait4` for the CLI and the children it reaps. The Python server runs separately. Check `quota_hits` for CPU throttling during the timed phase when cgroup counters are available.
- `rss_kib` is the largest individual resident memory high-water mark that `wait4` reports across the worker and its reaped children. It excludes any sum of simultaneous peaks. Each trial uses a fresh timer process. Its `launcher_kib` records the resident memory that can set a floor at launch.
- `robots_to_last_get_ms` sums the intervals between the server receiving each robots request and the last page request of that lease. Subtracting this from wall time still leaves response processing, startup, and shutdown alongside storage work.

The fixture serves small pages from one local origin. Repeat the comparison on the storage you plan to use before applying its results to a production queue.
