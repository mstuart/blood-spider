# Reuse a saved crawl

[Check the 0.35 manifest comparison](MANIFEST.md) for current recording and export measurements. This page describes the original 0.9 comparison.

If you already have a journal, [export its saved HTML](../../docs/offline.md) to test a schema without contacting the site again. Crawl again when you need current prices.

On a local site with 100 products, Spider 0.9.0 produced identical JSON Lines for all three operations. Each row contained the source URL, title, integer price in cents, and field checks.

| Operation | Wall time | HTTP requests |
| --- | ---: | ---: |
| First crawl with `--stream --journal` (one run) | 315.16 ms | 101 |
| Fresh crawl with `--stream` (median of 10) | 23.80 ms | 101 |
| `export` from the saved journal (median of 10) | 6.58 ms | 0 |

The journal held 45,088 bytes across its files. Recording cost more than a fresh crawl and one repeat combined. The 3.62 ratio of live to export medians applies only to subsequent passes on this fixture. Storage latency, page size, server response time, and cache state can change that ratio.

## Reproduce the measurements

From the repository root, use Python 3.10 or later and a Spider 0.9.0 executable at `./spider`. The script needs permission to bind a temporary port on `127.0.0.1`. It writes the journal to a temporary directory and removes it on exit.

```sh
python3 -I -B benchmarks/replay/run.py --spider ./spider > replay-local.json
```

The [script](run.py) serves 100 synthetic HTML pages over HTTP/1.1. The first product links to the other 99. Each live pass also fetches `/robots.txt`. Spider uses one job, zero delay, and zero retries. The server adds no delay.

After recording and one warmup per operation, the script alternates which command runs first in 10 pairs. Each timed interval includes process startup through exit and output capture. Fixture setup and verification run outside the timer. The script checks the request sequence, every source and value in order, and byte equality with the first output. After closing the server, it repeats the export and runs `audit --min-coverage 100`. All 100 pages passed, with 100 verified rows and no pending visits.

To check the [saved results](results.json) without a server or executable, run the following command.

```sh
python3 -I -B benchmarks/replay/run.py --verify
```

This check recomputes the expected product digest and timing summary, compares output digests across passes, and checks request and audit counts. The full JSON Lines digest varies across runs because the source URLs include the temporary port. Only a fresh run checks the output bytes against the live crawl.
