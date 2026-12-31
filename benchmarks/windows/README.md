# Compare fixed batches and request windows

Use this benchmark to see how response times affect [request windows](../../docs/https.md#keep-requests-moving-when-some-pages-are-slow). All three cases allow up to four requests at once. Fixed batches wait for the slowest request in each group of four. The window can start another request as soon as a slot opens, until it finishes a group of 16.

| JSON key | Spider version | Crawl options |
| --- | --- | --- |
| `baseline` | 0.12.0 | `--jobs 4` |
| `fixed` | 0.13.0 | `--jobs 4` |
| `window` | 0.13.0 | `--jobs 4 --window 16` |

Compare `fixed` with `window` to isolate the scheduling change on the same build. Compare `baseline` with `fixed` to check how the default schedule changed between versions.

## Run the comparison

Use Python 3.12 and OpenSSL on Linux or macOS. Build the [CLI](../../docs/pages/start.md#build-the-cli) and [HTTPS helper](../../pool/README.md#build-and-verify-the-worker) in release mode for each version. Run from the 0.13.0 repository root. Replace the first path with the directory containing both 0.12.0 executables.

```sh
old=/path/to/0.12.0
python3 -I -B benchmarks/windows/run.py \
  --baseline "$old/spider" --baseline-pool "$old/spider-pool" \
  --spider ./spider --pool ./spider-pool > local.json
```

The [runner](run.py) starts two loopback HTTP/1.1 servers. Plain HTTP uses Spider's native client. HTTPS uses each version's own helper and verifies a temporary certificate for `127.0.0.1`. Every run opens four connections and reuses them. The benchmark makes no external requests.

## Read the results

Each fresh CLI process reads `robots.txt`, fetches an index, discovers 64 departure boards, extracts each page's `h1`, and streams JSON Lines. The boards contain 8 to 16 departures each. The [CLI fixture](../../scripts/window.py) sets depth 1, a 65-page limit, zero delay, and zero retries. The runner checks the connection count, concurrency limit, and all 66 requests. Robots and the index must come first. A blocked link must never receive a request. All 65 rows must match the expected sources and values in discovery order. Each field check must report the same value, `ok` status, and 100 confidence.

Both delay profiles request 384 ms of total server sleep across the 64 boards. In `constant`, each board takes 6 ms of sleep. In `mixed`, 48 boards take 1 ms and 16 take 21 ms. A seeded shuffle changes the slow boards each round. All three cases and both transports use the same delays within a round.

The runner discards one warmup per case and workload. The six measured rounds use every ordering of the three cases once for each workload. The timer includes startup, network requests, extraction, output capture, and process exit. Fixture setup and output checks run outside the timer.

In `summary`, `median_ms` measures the complete process and `median_pages_per_s` is the median of the individual rates. Each rate counts 65 pages, including the index. `window_faster_than` counts paired rounds in which the window finished sooner. Inspect `rounds` for raw timings, run order, and server delays. Small differences can reflect host load and timer variation. These local workloads don't predict the speed of a remote crawl.

## Verify the recorded runs

From the repository root, use Python 3.12 to check [the CLI samples](results.json) and [the HTTPS helper samples](pool.json). This check runs offline without Spider binaries.

```sh
python3 -I -B benchmarks/windows/run.py --verify
```

Expect `Verified 72 CLI samples and 54 HTTPS helper samples`. The verifier regenerates the delays and execution order, checks sample counts and durations, and recomputes both summaries. It also checks the CLI driver and fixture hashes, row and request counts, connection limits, and per-run throughput. Pass `--verify local.json` to check your own CLI run alongside the recorded helper samples.

The [helper comparison](../../pool/README.md#build-and-verify-the-worker) measures only the HTTPS worker. Each run requests robots and 64 short responses over TLS. It uses nine measured rounds and labels the constant-delay workload `uniform`. Its 0.12.0 helper was compiled separately from the 0.12.0 source, so the two archives can have different baseline helper hashes. Compare times within each archive.
