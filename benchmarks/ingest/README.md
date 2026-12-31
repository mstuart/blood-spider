# Compare frontier imports

The clearest change in these development tests came from importing one URL per origin. On a shared Linux host, the candidate completed that workload sooner than Spider 0.13.0 in all 14 pairs across two runs. It parses each seed once and reuses a prepared SQL statement to schedule origins.

| Fresh URLs | Origins | Pairs | 0.13.0 median | Candidate median | Candidate faster |
| ---: | ---: | ---: | ---: | ---: | ---: |
| [10,000](fresh.json) | 10,000 | 7 | 386 ms | 210 ms | 7 of 7 |
| [10,000 repeat](repeat-fresh.json) | 10,000 | 7 | 362 ms | 228 ms | 7 of 7 |
| [50,000](fresh.json) | 100 | 7 | 718 ms | 676 ms | 4 of 7 |
| [50,000 repeat](repeat-fresh.json) | 100 | 7 | 735 ms | 818 ms | 2 of 7 |
| [1,000,000](million.json) | 100 | 2 | 17.33 s | 15.22 s | 2 of 2 |

With 100 origins, the results varied more. The 50,000-URL median favored the candidate in the first run and the baseline in the repeat. For 1 million URLs, the first pair took 19.34 seconds on 0.13.0 and 15.51 seconds on the candidate. With the order reversed, the candidate took 14.92 seconds and 0.13.0 took 15.32 seconds. Two pairs give limited evidence about typical import times.

Both executables reported `spider 0.13.0`. The `new` binary included the frontier changes under development for 0.14. The reports identify each binary by its SHA-256 digest. These tests measure fresh imports. See the [separate scheduler tests](../scale/README.md) for duplicate submissions and crawls with multiple workers.

## Check the archived timings

From the repository root, run the offline verifier with Python 3.12. It checks the workload sizes, sample counts, timing fields, and matching binary digests across reports, then recomputes the wall-time medians.

```sh
python3 -I -B benchmarks/ingest/run.py --verify
```

## Repeat the comparison

On Linux, set `OLD` to a trusted Spider 0.13.0 executable and [build the candidate](../../docs/pages/start.md#build-the-cli) as `./spider`. Allow 1 GiB of temporary disk space. The runner creates a fresh queue per sample and makes no HTTP requests.

```sh
out=$(mktemp -d)
for name in fresh million repeat-fresh; do
  python3 -I -B benchmarks/ingest/run.py --baseline "$OLD" --spider ./spider \
    --case "$name" > "$out/$name.json"
done
python3 -I -B benchmarks/ingest/run.py --verify --directory "$out"
```

The `fresh` and `repeat-fresh` cases use the same two smaller workloads. Each workload starts with the baseline and alternates the order each round. Match samples by position in the `old` and `new` arrays. The `ms` field measures elapsed time for `frontier enqueue`, including startup. The `cpu_ms` field combines child user and system CPU time. Seed generation, `status`, SQLite row counts, and `PRAGMA quick_check` run outside the timers.
