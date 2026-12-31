# Measure peak memory with large response bodies

The prototype used less peak resident memory and incurred fewer minor page faults in all 28 paired crawls. Median peak memory fell by 28% to 41%. Elapsed time varied on the shared Linux host. The prototype had a higher median elapsed time on both 1.46 MB workloads.

These are **development build measurements**. Both executables reported `spider 0.13.0`. The baseline (`window`) used a 16-page request window. The prototype (`borrow`) kept that window, moved replies into processing to avoid copying bodies, reserved space for replies and released consumed HTTPS frames after at least 16 KiB. Both used the same HTTPS worker. [The archive](results.json) identifies the three executables by SHA-256.

| Child pages | Protocol | Pairs | Baseline KiB | Prototype KiB | Baseline ms | Prototype ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 64 × 512 kB | HTTP | 8 | 25,562 | 18,482 | 135.092 | 96.995 |
| 64 × 512 kB | HTTPS | 8 | 24,336 | 16,896 | 382.543 | 262.897 |
| 16 × 1.46 MB | HTTP | 6 | 60,308 | 43,244 | 123.465 | 139.227 |
| 16 × 1.46 MB | HTTPS | 6 | 66,984 | 39,262 | 295.653 | 331.470 |

The table shows medians for each build. Body sizes use rounded decimal units. Each crawl also fetched `/robots.txt` and a small index.

## Check the archive offline

Run from the repository root with Python 3.12. This command uses only the standard library and repository files.

```sh
python3 -I -B benchmarks/bodies/run.py --verify
```

Expect `Verified 28 paired HTTP and HTTPS crawls (56 samples)`. The verifier rebuilds the fixture bytes, checks the original exports and executable hashes against recorded digests, validates the run order and counters, compares output hashes and recomputes the medians. Request and row checks run during measurement. The archive retains output hashes, so offline verification cannot replay those checks.

## Compare two local builds

On Linux, [build two CLI versions](../../docs/pages/start.md#build-the-cli) that support `--window` and [one compatible HTTPS worker](../../pool/README.md#build-and-verify-the-worker). Install the `openssl` command to issue a temporary certificate for `127.0.0.1`. Replace the paths below with your executables.

```sh
python3 -I -B benchmarks/bodies/run.py \
  --baseline /path/to/before/spider \
  --spider /path/to/after/spider \
  --pool /path/to/spider-pool > local.json
python3 -I -B benchmarks/bodies/run.py --verify local.json
```

The runner labels your baseline `window` and your candidate `borrow`. It checks local results without requiring the development builds or matching their timings. Compare `workloads.medium.summary` and `workloads.large.summary` in `local.json`. Each workload also includes every sample in `rows`. The zero-based `round` field pairs builds within a protocol.

## How the measurement works

[The fixture](fixture.py) appends 504,000 or 1,450,000 uncompressed bytes to each child of [the field benchmark](../field/network.py). It serves prebuilt HTTP/1.1 responses on loopback with no artificial delay. HTTPS uses the temporary local certificate authority with verification enabled.

Each round starts a fresh process per build and alternates which build runs first. All rounds count, including the first. Each CLI crawls to depth 1 with four jobs, a 16-page window, zero delay and no retries. It streams the `h1` values. The runner checks that robots and the index come first, that the crawler uses four connections and that it fetches each expected path once. It verifies each source URL, heading, success flag and row position. Both builds must produce identical output bytes across all rounds for each workload and protocol.

[The launcher](timed.py) starts the clock immediately before spawning Spider and stops when Linux `wait4` returns. Elapsed time (`ms`) includes CLI startup, output and exit. It excludes fixture setup, Python launcher startup and result validation. The launcher records user plus system time (`cpu_ms`), minor page faults (`faults`) and peak resident memory (`rss_kib`). Linux reports the largest individual process peak across Spider and its reaped children. This excludes the Python server and does not sum Spider and the HTTPS worker.
