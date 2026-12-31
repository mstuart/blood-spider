# Does rolling HTTP help when response times vary?

Compare fixed windows and rolling HTTP on the **same Spider binary**. Use the runs without memory sampling for the primary timing comparison. The separate monitored pairs show how much the [earlier memory sampler](../refill_memory/watch.py) can affect the comparison on your machine.

[See the first 128 crawls](RESULTS.md) for timing, CPU, memory and idle capacity.

## Run the comparison

Use Linux, Python 3.12, an optimized Spider binary and access to `/proc` for your own processes. No external Python packages are required. Keep other activity low and choose a new output path. The smoke check exercises all four configurations on one local server without saving a report.

```sh
r=benchmarks/scheduling
python3 -I -B "$r/test.py"
python3 -I -B "$r/schedule.py" --smoke --spider ./spider
python3 -I -B "$r/schedule.py" --run /tmp/scheduling.json --spider ./spider
python3 -I -B "$r/schedule.py" --verify /tmp/scheduling.json
```

The full run starts **128 fresh crawls**. Each uses HTTP on IPv4 loopback, four jobs, a window of 16, streaming JSONL, depth one, `--css h1`, zero client delay and zero retries. The only client flag that changes is `--rolling`. Never apply these delay settings to a site without checking its crawl policy.

| Workload | Child pages | Body per child | Server delay |
| --- | ---: | ---: | --- |
| small | 960 | 8 kB | None added |
| medium | 256 | 512 kB | None added |
| uniform | 64 | 8 kB | 9 ms each |
| sparse | 64 | 8 kB | Four at 99 ms and 60 at 3 ms |

The [sustained fixtures](../bodies/fixture.py) serve the first two workloads. The [delayed fixture](../window_tail/driver.py) shuffles slow positions with seed 2600 plus the zero-based round. Both delayed profiles request 576 ms of server sleep. Compare schedules **within** a workload. The two servers have different implementations.

Each workload has eight rounds. Each round runs a fixed and rolling pair without sampling and another pair with sampling. All four calls see the same pages and delay placement. We use all eight arrangements of pair order and the two orders within each pair, so each configuration occupies each position twice. No timing outliers are discarded.

## Read a report

- **Elapsed time** starts immediately before spawning Spider and ends when the timer has drained stdout and collected exit status. Active time starts when the server sees the robots request. Both include shutdown.
- **First output** is the time from spawn to the read containing the first complete index row (`index_ms`) or first complete child row (`child_ms`). Pipe buffering can give both the same timestamp. These are observations by the consumer.
- **CPU and memory** come from Linux `wait4`. CPU time sums user and system time. Context switches are split into voluntary and involuntary counts. Peak RSS is in KiB. These counters exclude the server and timer. CPU quota events apply to the shared cgroup and may include other processes.
- **Monitored runs** also sample proportional set size (PSS) with a 5 ms sleep and rescan process membership at 50 ms intervals. The longest gap between consecutive observations is `max_gap_ms`, or zero for a single observation. Samples can miss short peaks. A long sampling gap alone cannot establish that the crawler stalled.
- **Delayed runs** record the interval from entering each child handler to having its response ready to write. Service time spans the earliest start through the last ready response. The idle fraction is one minus total handler time divided by four times the span. It includes gaps during transfer and client work. A boundary is crossed when a later group starts before every earlier response is ready.

Summary values are medians of eight calls per configuration. Quota events and faster-round counts are totals. Each ratio is the median of eight **paired elapsed-time ratios**. A `plain_rolling_over_fixed` below one favors rolling. A `rolling_monitored_over_plain` above one means the monitored rolling calls tended to take longer. Report both workload sizes and both delay profiles. Eight pairs on loopback cannot predict public network performance.

## Check the evidence

Each crawl must fetch robots rules and the index first, use four connections, visit every allowed page exactly once and emit the expected ordered JSONL bytes. The [timer](clock_child.py) hashes stdout while draining it, rejects more than 4 MiB and stops a client after 20 seconds. A second deadline protects the whole process group. A failed check aborts the run.

Verification needs only the saved report and benchmark source. It checks the source digests, fixture bytes, trial order, counters, delayed traces, expected JSONL digests and recalculated summaries. The report records Spider's version and SHA-256. Offline checks cannot authenticate the original executable or timings. The live checks see the request stream. The report stores request counts and measurements.
