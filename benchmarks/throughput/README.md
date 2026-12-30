# Local pipeline throughput

On this local catalog, `--persistent` raised median throughput from 70 to 99 seeds/s with one slot and from 136 to 148 seeds/s with four. Persistent workers finished sooner in 18 of 20 paired rounds with one slot and 11 of 20 with four. The four-slot advantage was less consistent.

Both [pipeline modes](../../docs/pipeline.md) use the same binary and Python package. The default creates a temporary job file and launches `spider run` for each seed. Persistent slots send inline jobs to a long-lived `spider worker` process.

| Mode | Slots | Median seeds/s | Median records/s | Batch p50 (ms) | Batch p95 (ms) | Median request span (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| One-shot | 1 | 70.45 | 563.62 | 1,818 | 2,721 | 1,683 |
| Persistent | 1 | 99.04 | 792.34 | 1,294 | 2,000 | 1,168 |
| One-shot | 4 | 135.91 | 1,087.29 | 942 | 1,645 | 724 |
| Persistent | 4 | 148.01 | 1,184.06 | 866 | 1,405 | 664 |

The shared Linux x86-64 host reported an AMD EPYC 9V74 with a four-CPU quota. The runs used CPython 3.12.14, SQLite 3.53.1, and a release-mode build of Blood Spider 0.4.0 before final changes to the offline inspector UI. The worker, crawler, and scheduler code stayed the same. The [raw results](results.json) include SHA-256 hashes for the measured binary and Python sources.

## Workload and timing

[The runner](../workers.py) serves a catalog from one ephemeral IPv4 loopback port. Each of 128 independent seeds fetches `/robots.txt` and one page. The HTTP/1.0 server handles one request at a time and closes every connection, so persistent workers get no advantage from socket reuse. The plan allows four concurrent leases on this origin, one attempt per seed, no retries, no delay, depth zero, and a one-page limit. Use these settings only on a controlled fixture.

Every page contains eight products and a decoy link. Spider extracts a SKU, a title with an accent and an HTML entity, a link attribute, and a numeric price with a second selector as a witness. A pipeline stage lowercases the title. The runner checks every run, including warmups and memory profiles. It checks all 256 request paths and counts, verifies that robots requests never trail page requests, and compares all 1,024 exported rows in key order with expected sources, keys, and field values. Every seed must complete once with zero failures, duplicate keys, or filtered rows.

Every case starts with a fresh local SQLite queue. The timer covers `python3 -m pipeline work` from process creation through exit, including Python startup, native jobs, queue operations, commits, and shutdown. Queue initialization, export, and validation run outside the timer. The request span runs from the server parsing the first request headers to parsing the last. It excludes startup, the last response, final commits, and shutdown. A slot that runs out of work while another lease is active [waits at least 50 ms](../../pipeline/worker.py) before checking the queue again.

The runner discards one warmup round, then measures 20 rounds in a seeded shuffle. Each rate is the median of the individual batch rates. The p50 is the median batch duration. The nearest-rank p95 is the second slowest of 20 batches, a limited view of variability. These measurements describe small local jobs on a shared machine. Network delay, server capacity, connection reuse, and storage can change the results.

## Memory sampling

Three separate 128-seed runs per case measure resident set size (RSS). The runner sums the Python process and its descendants from Linux `/proc`, excluding the benchmark and catalog server. It sleeps 5 ms between scans. Reading process data and scheduling add time and can slow the crawl. The median gap between samples was 9.1 ms. Each raw sample stores `[elapsed_us, parent_KiB, descendants_KiB]`.

| Mode | Slots | Median sampled peak (KiB) | Direct child PIDs seen per run |
| --- | ---: | ---: | --- |
| One-shot | 1 | 42,384 | 25, 29, 29 of 128 |
| Persistent | 1 | 25,656 | 1 of 1 each time |
| One-shot | 4 | 32,340 | 19, 33, 29 of 128 |
| Persistent | 4 | 40,908 | 4 of 4 each time |

The sampler counts a child when it observes nonzero RSS. It missed most short-lived workers and can catch a child before it loads the Spider executable. A scan reads processes at slightly different times, and RSS can count shared pages more than once. These measurements cannot reliably rank peak memory use between modes.

Two additional persistent runs each processed 2,048 seeds and exported 16,384 records. With one slot, the median combined RSS rose from 25,404 KiB in the first quarter of samples to 27,836 KiB in the last. With four slots, it rose from 40,800 to 41,184 KiB. In both runs the increase came from the Python parent. Median descendant RSS stayed at 4,212 KiB and 16,852 KiB, respectively. One run per configuration cannot establish a memory bound.

## Reproduce the comparison

Run from the repository root on Linux with Python 3.11 or later, SQLite, and the matching 0.4.0 release binary. No additional Python packages are required.

```sh
python3 benchmarks/workers.py --spider ./spider --out benchmarks/local-workers.json
python3 benchmarks/workers.py --verify benchmarks/local-workers.json
```

Pass `--repo` to select a separate directory containing `pipeline/` and the executable. The runner resolves `--spider` relative to that directory. Add `--quick` for a 32-seed smoke test with one measured round, one memory pass, and no long runs.

Check the published fixture hashes, plan, execution order, sample counts, timing and RSS data, and summaries with the Python standard library alone.

```sh
python3 benchmarks/workers.py --verify
```
