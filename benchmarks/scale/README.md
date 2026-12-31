# Check frontier scheduling at scale

On a shared Linux host, polling a [persistent queue](../../docs/frontier.md) with 1 million pending URLs took a median of 91.74 ms on Spider 0.12.0 and 1.98 ms on 0.13.0. Loading that queue once took 22.00 s and 23.53 s, respectively. The import and polling costs depend on your disk and other work on the host.

- [Queue latency](latency.json) compares Spider 0.12.0 and 0.13.0 over seven rounds, alternating which build runs first. Each round resubmits fragment variants of 1,000 completed URLs on distinct origins, checks how many origins became ready, and requests an empty lease. It times `status` on that queue and on a separate queue with 1 million pending URLs across 100 origins. Each command includes process startup. Setup and SQLite checks fall outside the timers.
- [Bulk import](million.json) adds 1 million unique URLs and 100,000 fragment variants in one run. The first status snapshot precedes three 16-URL claims on distinct origins. Both queue tests use local disk without HTTP.
- [Default workers](work-0.json) and [workers with a 60-second policy cache](work-60000.json) each process 250 pages per origin across four loopback HTTP origins. Four processes share the queue. The runner checks every extracted heading against the fixture. Each worker caches successful policies independently when you enable caching. A longer lifetime can delay detection of a changed policy.

The workers fetched `robots.txt` 256 times by default and 8 times with caching. The cached run took longer, 8.78 s versus 4.63 s. Each configuration ran once, including startup and polling. These measurements show fewer policy requests but don't establish a throughput benefit.

## Verify the reports offline

Run this command from the repository root with Python 3.12. It checks counts and binary digests across the four files and recomputes the medians and rates.

```sh
python3 -I -B benchmarks/scale/verify.py
```

## Repeat the measurements

On Linux, [build Spider 0.13.0](../../docs/pages/start.md#build-the-cli) as `./spider` and set `OLD` to a trusted Spider 0.12.0 executable. Allow 1 GiB of temporary disk space for the two large queues. The commands save your reports in a new directory.

```sh
out=$(mktemp -d)
python3 -B benchmarks/field/queue_latency.py --baseline "$OLD" --spider ./spider \
  --urls 1000000 > "$out/latency.json"
python3 -B benchmarks/field/frontier.py --spider ./spider --urls 1000000 > "$out/million.json"
for ttl in 0 60000; do
  python3 -B benchmarks/field/work.py --spider ./spider --per-origin 250 \
    --robots-ttl-ms "$ttl" > "$out/work-$ttl.json"
done
python3 -I -B benchmarks/scale/verify.py --directory "$out"
```
