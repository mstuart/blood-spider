# Measure anonymous memory during inline HTTPS reads

In [96 local HTTPS crawls](results.json), the rolling reader reduced Spider's peak sampled anonymous memory in all 12 pairs at each body size. Only the 1.8 MiB profile showed a consistent drop in the CLI's overall resident high-water mark.

Both builds reported Spider 0.38.0 on x86-64 Linux 6.18.64. The baseline filled the frame buffer before copying the body. The [new reader](../../src/pool.blood) finishes large partial inline bodies directly in an owned buffer during rolling output. Buffered output uses the original read strategy. The report records the SHA-256 hashes of both executables and the shared helper.

| Profile and mode | Median CLI anonymous KiB, before → after | Median CLI high-water KiB, before → after | Pairs with lower high-water mark |
| --- | ---: | ---: | ---: |
| 512 kB, buffered | 33,516 → 33,516 | 40,238 → 40,728 | 1 of 12 |
| 512 kB, rolling | 2,008 → 1,504 | 8,640 → 8,726 | 5 of 12 |
| 1.8 MiB, buffered | 35,432 → 35,432 | 42,202 → 42,698 | 0 of 12 |
| 1.8 MiB, rolling | 5,896 → 4,064 | 12,508 → 11,214 | 12 of 12 |

At 512 kB, the rolling reader saved 504 KiB of anonymous memory at the median. Other resident pages at the sampled anonymous peak rose from 6,632 to 7,222 KiB. Those pages include executable and library mappings, which can differ between builds. The samples cannot attribute that increase to a particular mapping.

Timing varied even in the buffered control. For 512 kB buffered replies, the median paired CLI CPU ratio was 1.24 and five pairs used less CPU. Rolling CLI CPU ratios were 0.95 at 512 kB and 0.85 at 1.8 MiB, with seven and nine pairs using less CPU, respectively. These measurements leave the speed impact uncertain. The experiment did not measure public sites, compressed replies, or combined process memory.

## Run or verify the comparison

Verify the saved report from the repository root using Python 3.12 and the standard library.

```sh
python3 -I -B benchmarks/inline_memory/run.py --verify benchmarks/inline_memory/results.json
```

For a live comparison, use the [paired HTTPS benchmark's Linux prerequisites](../secure_frames/README.md), with permission to read `/proc/<pid>/smaps_rollup` for your child processes. From the repository root, point `--before` and `--after` at two optimized builds made with the same toolchain and flags. Use one [libcurl helper](../../pool/README.md) for both. Choose a new report path.

```sh
r=benchmarks/inline_memory
python3 -I -B "$r/test.py"
python3 -I -B "$r/run.py" --smoke --before ./prior --after ./spider --pool ./spider-pool
python3 -I -B "$r/run.py" --run /tmp/inline.json --before ./prior --after ./spider --pool ./spider-pool
python3 -I -B "$r/run.py" --verify /tmp/inline.json
```

The smoke check runs eight crawls with one child window each. A full run verifies 96 fresh crawls. Each profile uses four complete [BSR1 windows](../../pool/README.md#worker-protocol) per crawl with four jobs, an uncompressed loopback TLS fixture, and `SPIDER_POOL_MEMFD=0`. Each child body exceeds the 256 KiB inline threshold and fits within 2 MiB. Each window stays below 32 MiB.

| Profile | Children | Window | Approximate child size |
| --- | ---: | ---: | ---: |
| Medium | 256 | 64 | 512 kB |
| Large | 68 | 17 | 1.8 MiB |

Compare builds **within** a profile and mode. The window and request count change with page size. Each of 12 balanced rounds pairs the two builds in buffered mode, then rolling mode, or the reverse. The runner checks robots and index order, all requests, four connections, field values, and the digest of the entire ordered JSONL output. Offline verification needs the matching benchmark sources. It checks settings, fixtures, output digests, trial order, sample consistency, and summaries. It cannot authenticate the recorded measurements.

## Read the memory samples

Each trace entry records elapsed nanoseconds, CLI resident KiB, and CLI anonymous KiB from the same Linux rollup. The sampler waits 5 ms between reads and keeps samples while both Spider and its helper are present.

- `cli_anon_kib` is the highest observed `Anonymous` value. It includes the stack, heap, and other anonymous pages. It cannot isolate the body buffer or identify a particular allocation.
- `cli_other_at_anon_peak_kib` is `Rss - Anonymous` at the first sample with the highest anonymous value. It includes file mappings and can include other shared pages.
- `cli_rss_kib` and `pool_rss_kib` are the largest observed Linux `VmHWM` values. Their peaks can occur at different times. The two sampled CLI components need not add up to `VmHWM`.

The [paired report definitions](../secure_frames/README.md#reading-a-report) apply to timing, CPU, medians, and within-round ratios. Sampling can miss short peaks or late changes and adds overhead. Inspect `min_samples`, `max_last_gap_ms`, and the raw traces before drawing conclusions.
