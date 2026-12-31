# Compare rolling and fixed crawls with aiohttp

Use this benchmark to check whether [rolling requests](../../docs/rolling.md) close the gap on the [mixed workload](../sustained_peer/RESULTS.md). In the earlier comparison, Spider's active throughput at 16 jobs was 0.83 times Python's on HTTP and 0.70 times Python's on HTTPS. Spider led at four jobs. This runner measures both clients again in every round.

[See the results](RESULTS.md) for all 128 crawls or [compare the two HTTPS helpers](POOL.md) with the same CLI. To verify both published tables from the repository root, run `python3 -IBS benchmarks/mixed_rolling/tables.py`.

## Run the comparison

Use an idle Linux host with OpenSSL, Python 3.12, aiohttp 3.14.5, lxml 6.2.1, a release build of Spider, and the [matching HTTPS helper](../../pool/README.md#build-and-verify-the-worker). From the repository root, activate the Python environment and check all 16 configurations on 101 pages. The smoke test writes no report.

```sh
runner=benchmarks/mixed_rolling/run_mixed.py
python3 -I -B "$runner" --smoke --spider ./spider --pool ./spider-pool
```

Use a new output path for the full comparison. Keep the report with the source revision and its checksum.

```sh
report=benchmarks/local-mixed.json
python3 -I -B "$runner" --run "$report" --spider ./spider --pool ./spider-pool
```

For CI, run the synthetic tests and verify a saved report. Both commands use only the Python standard library. Replace the report path with the artifact to check.

```sh
python3 -I -B benchmarks/mixed_rolling/test.py
python3 -I -B benchmarks/mixed_rolling/run_mixed.py --verify benchmarks/local-mixed.json
```

Expect `Verified 128 crawls` and a table. Verification checks the [original runner](../sustained_peer/run_peer.py) and fixture source hashes against its saved configuration. It also checks the new runner and accounting code, trial order, counts, output digests, timing bounds, and summaries. Only live runs check the actual requests, executables, and Python output bytes.

## Compare schedules within each transport

Run four cases per round at 4 and 16 jobs on each transport. Across eight rounds each case runs twice in every position and follows every other case twice within rounds. Each trial starts a new process with a 60-second deadline.

| Case | Transport | What changes |
| --- | --- | --- |
| `fixed16` | Both | Use the original `--window 16` comparison. |
| `rolling16` | HTTP | Add `--rolling` to refill a shared connection pool as requests finish. |
| `private16` | HTTP | Use `--rolling-per-worker` to give each worker its own connection. |
| `fixed64` | HTTPS | Increase the helper window to 64. Spider waits for each window before emitting rows. |
| `rolling64` | HTTPS | Add `--rolling` to process ordered responses as the helper delivers them. |
| `peer` | Both | Run the original [aiohttp and lxml client](../field/peer_client.py). |

HTTPS rolling requires a window above 16. Compare `fixed64` with `fixed16` to measure the window change, then `rolling64` with `fixed64` to measure incremental processing. HTTP rolling can look ahead up to 64 pages with a window of 16, subject to its byte limit. The job count caps simultaneous requests in every case.

Each trial requests robots, an index, and 999 children from one IPv4 loopback origin over HTTP/1.1. The fixture serves 17,774,797 HTML bytes and delays 43 children by 12 ms each and the other 956 by 1 ms each. Spider uses `--depth 1 --limit 1000 --stream --css h1 --delay-ms 0 --retries 0`. Every Spider run must match the complete checked JSONL stream in discovery order. Python writes smaller rows in completion order. Every client must return the same 1,000 URL and heading pairs after sorting.

## Read the table and service curve

Compare **Active vs. Python** with 1. A ratio above 1 favors the listed Spider case. **Active wins** counts rounds above 1. **Active vs. fixed** uses the same window for each rolling case and compares `fixed64` with `fixed16`. Ratios are medians of within-round ratios. The report also includes every pair of Spider cases under `summary.ratios`.

- **Pages/s** includes process startup through exit. **Active pages/s** starts when the server reads the robots request. **Startup ms** includes imports, initial connection setup, and any initial TLS handshake. Numeric addresses avoid external DNS. Other connections, extraction, output, and shutdown still count toward active time.
- **CPU ms** uses Linux `wait4` user and system time for the client and reaped descendants, including Spider's HTTPS helper. HTTPS uses verified temporary certificates and the regular pipe transport. The measurements include helper costs without isolating them. The server runs separately. Rates and times in the table are medians.
- Each row's `curve_ns` starts at the first child wait and marks the end of waits 100, 200, through 900 and 999 in completion order. All timestamps are relative to the robots request. `summary` gives the median at each point in `curve_ms`. These marks precede response writes, so they cannot establish when the CLI emitted a row.
- `service_ns[n]` records time with exactly `n` overlapping child waits. See `mean_ms` for the [four components of active time](../sustained_peer/RESULTS.md#where-the-mixed-crawl-spent-time). Use these to see whether a faster run reduced gaps or increased overlap. The server measures waits, which can exceed their requested durations.
- `quota_hits` counts cgroup CPU throttling events during the trials when available. All trials count. There are no separate memory runs. The Linux RSS counter records the largest individual high-water mark across the client and its reaped descendants.
