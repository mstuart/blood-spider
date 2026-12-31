# Large HTTPS windows on Linux

## Compare four, eight, and sixteen pages per window

With four jobs and a four-page window, the prototype finished faster in all ten paired runs against the 0.22.0 build. The median paired elapsed time ratio was 0.621. At that window size, peak memory barely changed. Choosing four pages instead of sixteen on the prototype reduced the median combined memory peak from 60,172 to 25,822 KiB.

| Configuration | Elapsed | CPU | Combined peak PSS |
| --- | ---: | ---: | ---: |
| 0.22.0, window 4 | 540.64 ms | 479.65 ms | 25,828 KiB |
| Prototype, window 4 | 336.14 ms | 253.43 ms | 25,822 KiB |
| Prototype, window 8 | 374.04 ms | 295.65 ms | 37,200 KiB |
| Prototype, window 16 | 390.99 ms | 346.08 ms | 60,172 KiB |
| aiohttp and lxml | 1,032.67 ms | 1,013.46 ms | Unmeasured |

Both local release builds used the same 0.22.0 HTTPS helper with `SPIDER_POOL_MEMFD=1`. The reference CLI used pipes when every request in a window could start together. The prototype also uses the memory-backed file for those windows. The helper stages bodies in shared memory in either case. The [Python client](../field/peer_client.py) uses aiohttp 3.14.5 and lxml 6.1.1 on Python 3.12.14. It emits smaller records in completion order.

The [66 trials](windows.json) used a loopback server with 129 pages, 186,630,260 bytes of HTML, four connections, and no added delay. The runner verified request coverage, robots exclusions, URLs, headings, and success flags. All Spider runs produced identical output bytes. The timing medians include startup and shutdown across ten rounds in rotating order. Four separate rounds per Spider configuration sampled the client and helper's combined proportional set size (PSS). Sampling can miss short peaks. No trial recorded a CPU quota hit. On sites with uneven response times, [larger windows](../windows/) can reduce idle time.

Verify the archive offline with Python 3.12. The [runner](windows.py) checks the archive digest, fixture, trial order, counters, output digests, and timing medians. It reports the median memory peaks from the samples.

```sh
python3 -I -B benchmarks/poolstore/windows.py --verify
```

To repeat the comparison, use Linux with the [worker prerequisites](#repeat-locally), a reference CLI, the CLI under test, and one compatible helper. Read the [visibility and lifetime warnings](../../pool/README.md#opt-in-to-memory-backed-window-transfers-on-linux) first. Install the Python packages in a virtual environment or omit `--peer` to compare Spider builds alone.

```sh
python3 -m pip install aiohttp==3.14.5 lxml==6.1.1
python3 -B scripts/compact_frames.py ./spider
python3 -I -B benchmarks/poolstore/windows.py --peer \
  --baseline /path/to/reference/spider --spider ./spider --pool ./spider-pool > local-windows.json
python3 -I -B benchmarks/poolstore/windows.py --verify local-windows.json
```

Compare `before4` and `after4` to isolate the build change. Compare `after4`, `after8`, and `after16` to vary the window on the same build. Pass `--workload small` to test 1,000 small pages.

## Compare Spider 0.19 with a Python crawler

We ran each configuration 12 times on 129 pages from a local HTTPS server. The 186,630,260 bytes of HTML were identical across configurations. Each crawler used four connections. The test checked the request set, robots rules, URLs, headings and success flags. Spider used windows of 16 and returned records in order. The [Python client](../field/peer_client.py) writes shorter records as tasks finish. It uses aiohttp 3.14.5 and lxml 6.1.1.

| Configuration | Median elapsed | Median from first request | Median CPU |
| --- | ---: | ---: | ---: |
| Spider 0.19, pipes | 650.11 ms | 634.48 ms | 638.93 ms |
| Spider 0.19, memory-backed windows | 372.68 ms | 357.06 ms | 311.71 ms |
| Python 3.12.14, aiohttp and lxml | 1,123.18 ms | 930.25 ms | 1,110.65 ms |

The memory-backed transport finished faster in 11 of 12 pairs against pipes and all 12 against this Python client. The median paired elapsed ratios were 0.595 and 0.322. They differ from ratios of the table medians. The [36 trials](peer.json) rotated order and recorded zero CPU quota hits. Each comparison used the same locally compiled Spider release binary and worker. The test included process startup, TLS, parsing, selectors and output.

An earlier [development run](peer-development.json) won 9 of 12 pairs against pipes and 11 of 12 against Python. Timing varied across runs on this shared Linux machine. These measurements cover large responses on loopback. For small pages, high latency or slow origins, try your own crawl before enabling the setting. [Check who can read response data](../../pool/README.md#opt-in-to-memory-backed-window-transfers-on-linux) first.

To repeat, build the client and worker as described below. In a Python 3.12 virtual environment, run these commands from the repository root.

```sh
python -m pip install aiohttp==3.14.5 lxml==6.1.1
python -I -B benchmarks/poolstore/check.py --smoke ./spider ./spider-pool
python -I -B benchmarks/poolstore/peer.py --spider ./spider --pool ./spider-pool --rounds 12 > local-peer.json
python -I -B benchmarks/poolstore/peer.py --verify local-peer.json
```

## Compare earlier builds

A development build using [memory-backed windows](../../pool/README.md#opt-in-to-memory-backed-window-transfers-on-linux) finished a 129-page loopback crawl faster than Spider 0.17.1 in **18 of 24 pairs** and faster than 0.15 in **21 of 24**. The median paired elapsed ratios were 0.672 and 0.643 respectively. The test used four jobs and windows of 16, with 186,630,260 bytes of uncompressed documents. A trace of one window showed a single bounded file read per 1.46 MB page. Small replies still travel on the pipe.

These are development measurements on a shared Linux host. They cover the opt-in transport only. The worker used in these trials predates the file-size-limit fallback and the guard for pre-defined `_GNU_SOURCE`. A later build can have a different hash. The worker still verifies TLS and enforces the same limits. Read the [visibility and lifetime warnings](../../pool/README.md#opt-in-to-memory-backed-window-transfers-on-linux) before enabling the setting.

## Timings

The table gives median elapsed milliseconds from launch through process exit. The labels match the [144 archived samples](results.json). Both reference builds used the 0.17.1 worker. The candidate used a patched 0.17.1 client and worker built from a checkout of `a8a6468`. The archive identifies all five binaries by SHA-256.

| Workload | Rounds | 0.15 `prior` | 0.17.1 `baseline` | Candidate `fast` |
| --- | ---: | ---: | ---: | ---: |
| 129 large pages, first | 12 | 565.8 | 556.0 | 314.4 |
| 129 large pages, reverse start | 12 | 491.8 | 452.0 | 343.5 |
| 65 medium pages | 6 | 93.1 | 99.4 | 78.1 |
| 17 large pages | 6 | 128.5 | 105.2 | 102.2 |
| 1,000 small pages | 6 | 114.6 | 156.8 | 137.7 |

For each block the three builds rotated one position per round and switched direction after three rounds. The repeat started in reverse order. The candidate won nine of twelve sustained pairs against 0.17.1 in each block. Its paired median elapsed ratios were 0.607 and 0.687, and its CPU ratios were 0.552 and 0.659. Results on small pages were mixed. The candidate tied 0.15 on wins and took longer by independent medians. The fixture's synthetic padding, TLS on loopback and shared CPU limit generalization to other sites. No measured trial recorded a CPU quota hit.

## Memory

Linux `wait4` reports the largest single process's peak RSS, including reaped children. On 129 pages its median was 31,616 KiB for both the candidate and 0.17.1, and 40,040 KiB for 0.15. A separate block of six rounds sampled both the worker and the client through `/proc/<pid>/smaps_rollup`. Peak summed proportional set size (PSS) counts shared pages proportionately and includes file-backed memory.

| Median of sampled peaks, KiB | 0.15 | 0.17.1 | Candidate |
| --- | ---: | ---: | ---: |
| Combined PSS | 70,372 | 61,620 | 60,920 |
| Combined RSS | 71,762 | 63,010 | 62,310 |
| Shared-memory PSS | 0 | 0 | 22,784 |

The sampler read each process in sequence with a 1 ms pause between samples. Brief peaks may be missed. The two newest builds had similar total memory use. Instrumented trials were excluded from timings.

## Verify offline

From the repository root with Python 3.12, check the archive digest, fixture bytes, schedule, counters, output hashes, rates and medians. The second command tests rejection of altered records.

```sh
python3 -I -B benchmarks/poolstore/compare.py --verify --summary
python3 -I -B benchmarks/poolstore/check.py
```

Live runs additionally check every request path, the four connections, each URL, success flag, heading and discovery order, and byte-identical Spider stdout. A temporary certificate authority signs a loopback certificate. The fixture sends robots rules and an index with a denied URL and a duplicate fragment link. See the [sustained comparison](../sustained/README.md) for the shared fixture and measurement conventions.

## Repeat locally

Use Linux with readable procfs, cgroup v2 CPU statistics, memfd sealing support, a free worker descriptor 3 and a file size limit of at least 32 MiB. Use Python 3.12, OpenSSL, a C11 compiler, libcurl development headers and Blood 0.0.27. Build the reference CLIs from tags `v0.15.0` and `v0.17.1` with `blood build --release --frozen -o spider` in separate checkouts. Build the 0.17.1 helper in its checkout and the candidate from the source under test. The archived timings used `-O2` for each worker.

```sh
cc -std=c11 -O2 -Wall -Wextra -Werror /path/to/v0.17.1/pool/main.c -lcurl -o baseline-pool
blood build --release --frozen -o spider
cc -std=c11 -O2 -Wall -Wextra -Werror pool/main.c -lcurl -o spider-pool
python3 -I -B pool/store.py ./spider-pool
python3 -I -B benchmarks/poolstore/check.py --smoke ./spider ./spider-pool
python3 -I -B benchmarks/poolstore/compare.py \
  --prior /path/to/v0.15.0/spider --baseline /path/to/v0.17.1/spider \
  --baseline-pool ./baseline-pool --fast ./spider --fast-pool ./spider-pool > local.json
python3 -I -B benchmarks/poolstore/compare.py --verify local.json --summary
```

The runner sets `SPIDER_POOL_MEMFD=1` for child processes. Both stock helpers ignore it. Choose a quiet machine and a temporary directory that permits running the memory sampler's wrapper. A new run uses fresh ports, certificates and scheduling. Expect different timing values and output hashes. The packaged runner combines the originally separate blocks into a single command.
