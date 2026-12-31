# Compare large inline HTTPS replies

Run two Spider builds against the **same** local TLS server and libcurl helper. This measures the effect of a CLI change separately for buffered and rolling HTTPS output. Use two optimized builds made with the same compiler and settings. Keep the host quiet and choose a new report path.

## How much memory did the change save?

On Linux, a rolling crawl can now read the rest of a large inline HTTPS reply directly into the page buffer. This avoids holding another copy of that body. Total resident memory includes more than those buffers.

- In the [first trial](trial.json) and [repeat](repeat.json), a prototype used the new reader in both modes. At 512 kB, the rolling CLI's peak RSS fell in all 12 pairs in each run. The median paired ratios were 0.954 and 0.960. Buffered output saw little change. Another verification job overlapped the first 11 seconds of the first trial.
- The [rolling-only build](rolling.json) kept the original buffered path. At 512 kB, rolling peak RSS fell in only two of 12 pairs and the median paired ratio was 1.020. Peak RSS rose on small replies even though they bypassed the new path. Elapsed times varied across rounds and controls.
- A [follow-up on the same binaries](../inline_memory/) measured anonymous memory separately at 512 kB and 1.8 MiB. It fell in every rolling pair at both sizes. The total resident high-water mark fell consistently only on the larger replies.

All three reports here include the 96 timed crawls for that run. Check all three with `python3 -I -B benchmarks/secure_frames/paired.py --verify FILE`, replacing `FILE` with the path to each report. Treat these as measurements of the local fixture. They do not establish a general throughput gain.

## Repeat a comparison

The live runner needs Linux 5.3 or newer with pidfds, access to your own processes under `/proc`, Python 3.12, OpenSSL and a temporary directory that permits execution. The [helper build instructions](../../pool/README.md) cover libcurl. The Python tools use only the standard library.

```sh
r=benchmarks/secure_frames
python3 -I -B "$r/test.py"
python3 -I -B "$r/paired.py" --smoke --before ./prior --after ./spider --pool ./spider-pool
python3 -I -B "$r/paired.py" --run /tmp/secure.json --before ./prior --after ./spider --pool ./spider-pool
python3 -I -B "$r/paired.py" --verify /tmp/secure.json
```

The smoke test runs eight crawls with 17 children each. It accepts the same Spider binary twice and saves no report. The full comparison requires distinct builds and runs **96 fresh Spider processes** across the two workloads. Each workload has 12 rounds. Each round pairs the two builds in buffered mode and in rolling mode. In each four-round block every combination of build and mode runs once in each position. All measured rounds count.

## Workloads and checks

The [existing HTTPS fixtures](../refill_memory/INCREMENTAL.md) serve uncompressed pages over HTTP/1.1 with a temporary CA and an IPv4 loopback certificate. The control has 960 children of about 8 kB. The medium workload has 256 children of about 512 kB, above the 256 KiB inline read threshold. Both use four jobs, a window of 64, depth one, zero delay and retries, `--stream --css h1` and `SPIDER_POOL_MEMFD=0`. Only the rolling mode adds `--rolling`. Each child window contains exactly 64 requests, which selects [BSR1](../../pool/README.md#worker-protocol) and stays under the 32 MiB window budget.

Every trial checks robots and index order, all allowed request paths exactly once, four connections and every extracted heading and URL. The runner also compares the full ordered JSONL digest with [independently constructed output](../rolling_buffer/compare.py). It checks executable hashes before and after the run. A failure or 60-second trial timeout aborts the comparison.

Offline verification requires the report and matching benchmark sources. It regenerates the fixture and output digests and checks the settings, binary identities, row order, counters and summaries. It cannot authenticate measurements or reconstruct the live request log.

## Reading a report

For each workload and mode, `before` and `after` give medians. Each `after_over_before` ratio is the median of 12 within-round ratios. A throughput ratio above 1 favors the new build. For elapsed time, CPU and memory, lower ratios favor it. The `lower` and `equal` counts compare the new build with the old in those same pairs.

- **Elapsed time** starts before spawning Spider and ends when the timer observes its exit. Pages per second includes the index and all children. The timed work includes TLS, extraction, output and process shutdown. A separate process drains the output and validates it after exit.
- **CPU** uses the Linux process CPU clock for Spider alone, read after exit and before reaping. The `wait4` total includes the one reaped helper. Subtracting CLI CPU estimates helper CPU, including its brief shell launcher and rounding in the total. Neither CPU figure includes the fixture or timer.
- **Peak RSS** uses the largest observed `VmHWM` in KiB for each process separately. A temporary shell script records its PID and immediately executes the helper, as in the [pool benchmark](../poolstore/compare.py). The timer checks both parent IDs. It waits 5 ms between reads, waking at CLI exit. The high-water marks can miss growth after the final complete sample. Check the minimum sample count and largest gap from the last sample to exit. The two peaks can occur at different times and include shared pages.
- **Quota hits** sum Linux cgroup throttling events across the trials when available. They may reflect other processes on the host. Sampling, CPU contention and the local server can affect the timings. Compare both workloads and modes before drawing conclusions about this host. Public sites can behave differently.
