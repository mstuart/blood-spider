# Choose a rolling HTTPS window

Compare Spider windows of 4, 16, and 64 with the [aiohttp and lxml client](../field/peer_client.py) at four concurrent requests. The largest window reaches the 32 MiB allowance with 64 children of exactly 512 KiB. With 1.8 MiB children, choose 4 or 16 to finish this crawl.

## Run the comparison

Use an idle Linux host with OpenSSL, readable `/proc/*/smaps_rollup`, Python 3.12, aiohttp 3.14.5, and lxml 6.2.1. Build Spider 0.43 and its [matching HTTPS helper](../../pool/README.md#build-and-verify-the-worker). Run these commands from the repository root. The smoke check runs each client twice with 8 KiB children and writes no report.

```sh
runner=benchmarks/small_rolling/run_small.py
python3 -IB "$runner" --smoke --spider ./spider --pool ./spider-pool
```

For a full run, choose a new report path. Allow about 1 to 3 minutes as a planning estimate. The runner starts 105 client processes and serves about 4 GiB of HTML over loopback. Each measured process has a 60-second deadline. The server shares a paragraph across responses in memory. Only the JSON report persists after the temporary TLS files are removed.

```sh
report=benchmarks/local-small-rolling.json
python3 -IB "$runner" --run "$report" --spider ./spider --pool ./spider-pool
```

Run the synthetic tests or check an existing report with the Python standard library.

```sh
python3 -IBS benchmarks/small_rolling/test.py
python3 -IBS benchmarks/small_rolling/run_small.py --verify "$report"
```

Expect `Verified 104 complete crawls and one over-budget probe` and a table. Verification regenerates the response manifest and output hashes, checks the trial order, requests, counters, and sample bounds, and recomputes the table. Keep the source revision with the report. The live runner checks the executables before and after the run. The offline verifier checks the recorded build identifiers and cannot authenticate the original measurements.

## Read the results

Each fresh process reads robots rules and a seed, then fetches 64 children over verified HTTP/1.1 on IPv4 loopback. Children contain an uncompressed paragraph followed by a unique heading. Each body is 8,192, 524,288, or 1,887,437 bytes. The fixture adds no delay. Both clients use four connections, skip a duplicate and a denied URL, and stream a result for every allowed page.

Spider uses `--depth 1 --limit 65 --stream --css h1 --jobs 4 --delay-ms 0 --retries 0 --rolling` and the regular pipe transport. Spider emits checked records in discovery order. Python emits smaller records in completion order. The runner requires exit 0, exactly 66 requests, and 65 matching URL and heading pairs. It checks every output byte against the expected format and order for that client.

The [mixed benchmark](../mixed_rolling/README.md) supplies the four-client schedule. The 8 KiB and 512 KiB workloads each use eight timing rounds. For the three clients that finish at 1.8 MiB, six rounds cover every order. Each case appears twice in each position and follows each other case twice within rounds.

- **First ms** and **Child ms** measure the time from launch to the first complete seed and child lines at the output pipe. Lines in one read share a timestamp.
- **Wall ms** measures launch through exit. **Pages/s** divides all 65 rows by that time, including runtime startup, TLS, extraction, and shutdown. **Steady/s** divides the remaining 63 children by the time from the first child line to the last. A short run can make this rate sensitive to output buffering.
- **Peak PSS MiB** is the median of two separate memory runs in opposite orders. The [Linux sampler](../refill_memory/watch.py) sums proportional set size across the client and its descendants at each sample, including Spider's helper. It waits 5 ms between samples and rescans session membership every 50 ms after detecting the helper. Each Spider run requires at least one joint sample. Short peaks can fall between reads. The fixture and observer run outside the measured tree.
- **Wall vs. peer** and **Steady vs. peer** show median within-round speed ratios. Values above 1 favor Spider. Parentheses count Spider wins and total rounds. The table uses medians for the individual client metrics. Raw trials include CPU time and cgroup throttling counts when available.

## Check the window limit

The [rolling HTTPS limits](../../docs/rolling.md#read-https-pages-as-they-arrive) apply to all bodies in a window, including pages already emitted. At 1,887,437 bytes each, 17 full children fit within 32 MiB. The eighteenth exceeds both the uncompressed wire and decoded budgets.

The runner checks window 64 once on this workload, outside the timed and sampled rounds. It requires exit 2 and verifies the ordered output prefix and the requests admitted around the limit. The helper can close the pipe when its wire budget runs out, so Spider can report `CrawlError.Transport` or `CrawlError.Limit`. The report preserves the actual diagnostic. A transport error by itself does not identify the cause on a live site. The table omits rates, ratios, and memory figures for this incomplete crawl.
