# Should Spider start another request before it writes the next row?

We tried this change on a development build of 0.33. The new schedule finished ahead of 0.32 rolling in **35 of 72 pairs** and ahead of fixed windows in **8 of 72**. Median peak memory rose in all three sets with 512 kB responses. **We left the change out of the release.**

For responses that arrive together, try `--jobs 4 --window 16` with `--rolling` off. For a queue with occasional slow responses, see the [separate delayed-response tests](../window_tail/). The tables below cover loopback servers without added delays.

## What we measured

We used Linux x86-64 with a four-CPU quota and Blood 0.0.27 release builds. The baseline comes from [0.32](https://github.com/mstuart/blood-spider/commit/69dd6b6). **Trial** means the 0.33 source with the [early refill patch](../rolling_buffer/refill.patch) applied. Both builds used the same 0.33 HTTPS helper. The patch affects rolling HTTP only. Use the archived executable hashes to identify these measurements. Other source and host differences can affect timing.

We ran 240 Spider crawls with four jobs and a fixed window of 16, plus 48 Python crawls with four concurrent requests. Each included the index. Its children contained about 8 kB each for the 1,000-page crawl, 512 kB for 65 pages and 1.46 MB for 17 or 129 pages. The [Python client](../field/peer_client.py) used aiohttp 3.14.5 and lxml 6.2.1. It refills requests as they finish and emits smaller records in completion order. The harness checked every URL, heading, success flag and connection count. It also checked discovery order for both Spider builds.

The tables show median elapsed time including startup and median peak resident memory as reported by Linux `wait4`. Each measurement starts a fresh process. Linux reports the largest individual peak and does not sum concurrent processes. Quota events count CPU throttling during the trials. Other activity on this shared host, including short local checks, can affect results even without throttling.

## Initial comparison

Each program ran six times per workload across both forward and reverse orders. Both Spider builds finished faster than this Python program on all eight medians. On the 129-page HTTP crawl, the memory difference was small.

| Pages | Protocol | 0.32 ms | Trial ms | Python ms | 0.32 KiB | Trial KiB | Python KiB | Quota events |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | HTTP | 73.75 | 77.24 | 911.89 | 7,870 | 7,948 | 38,618 | 0 |
| 1000 | HTTPS | 118.27 | 126.95 | 1,159.68 | 8,960 | 8,960 | 39,422 | 0 |
| 65 | HTTP | 57.58 | 53.94 | 758.08 | 17,328 | 17,130 | 40,304 | 0 |
| 65 | HTTPS | 148.66 | 142.50 | 911.54 | 16,896 | 16,896 | 43,524 | 0 |
| 17 | HTTP | 64.18 | 49.42 | 553.44 | 36,908 | 37,148 | 46,026 | 0 |
| 17 | HTTPS | 114.71 | 145.17 | 531.29 | 31,616 | 31,616 | 50,250 | 0 |
| 129 | HTTP | 311.39 | 259.53 | 934.89 | 46,302 | 46,200 | 46,680 | 0 |
| 129 | HTTPS | 936.73 | 802.88 | 1,426.21 | 31,616 | 31,616 | 50,406 | 0 |

## Repeat

We repeated six workloads with 12 pairs each. On 129 pages, the relative order of the two Spider builds reversed on both HTTP and HTTPS. This experiment does not establish a fixed-window speed improvement.

| Pages | Protocol | 0.32 ms | Trial ms | 0.32 KiB | Trial KiB | Quota events |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 65 | HTTP | 44.49 | 49.38 | 17,056 | 17,284 | 0 |
| 65 | HTTPS | 129.66 | 113.51 | 16,896 | 16,896 | 0 |
| 17 | HTTP | 53.95 | 50.33 | 36,598 | 36,970 | 0 |
| 17 | HTTPS | 112.62 | 93.33 | 31,616 | 31,616 | 0 |
| 129 | HTTP | 283.09 | 339.36 | 46,674 | 45,890 | 0 |
| 129 | HTTPS | 618.55 | 625.24 | 31,616 | 31,616 | 0 |

## After the first request

For the initial comparison, start the clock when the server receives the robots request. This removes most of the cost of launching Python and importing its packages. Active time still includes client shutdown.

| Pages | Protocol | 0.32 ms | Trial ms | Python ms |
| --- | --- | ---: | ---: | ---: |
| 1000 | HTTP | 71.04 | 73.89 | 344.88 |
| 1000 | HTTPS | 98.67 | 105.58 | 426.19 |
| 65 | HTTP | 54.06 | 51.04 | 184.49 |
| 65 | HTTPS | 130.03 | 126.05 | 235.52 |
| 17 | HTTP | 61.19 | 46.90 | 140.33 |
| 17 | HTTPS | 96.30 | 128.70 | 168.58 |
| 129 | HTTP | 309.30 | 254.87 | 531.79 |
| 129 | HTTPS | 917.51 | 780.60 | 1,033.81 |

## Rolling HTTP

We also ran 144 rolling and 72 fixed-window HTTP crawls with streaming output, four jobs and a window of 16. These trials used a process memory sampler with a 5 ms interval. Compare times within this section because sampling adds overhead. Each set compared 12 rounds on 960 small children and 12 on 256 medium children. The trial schedule can start a replacement request before Spider finishes processing a successful response. The paired counts show how often that schedule won on elapsed time. A short synthetic reader check ran near the start of set 2. We kept every sample and added set 3.

| Trial set | Child size | 0.32 rolling ms | Trial rolling ms | Trial fixed ms | Faster than 0.32 rolling | Faster than Trial fixed | 0.32 rolling KiB | Trial rolling KiB | Trial fixed KiB | Quota events |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 8 kB | 223.869 | 182.996 | 99.313 | 7/12 | 2/12 | 9,102.0 | 8,926.0 | 8,192.0 | 0 |
| 1 | 512 kB | 283.441 | 221.242 | 184.715 | 9/12 | 2/12 | 16,358.0 | 17,742.0 | 17,380.0 | 1 |
| 2 | 8 kB | 137.19 | 130.883 | 75.692 | 6/12 | 1/12 | 9,032.0 | 9,078.0 | 8,192.0 | 0 |
| 2 | 512 kB | 227.137 | 242.993 | 156.407 | 4/12 | 0/12 | 15,858.0 | 16,430.0 | 17,290.0 | 0 |
| 3 | 8 kB | 123.822 | 129.497 | 60.059 | 4/12 | 0/12 | 9,108.0 | 8,982.0 | 8,192.0 | 0 |
| 3 | 512 kB | 202.851 | 228.069 | 147.053 | 5/12 | 3/12 | 16,084.0 | 16,198.0 | 17,498.0 | 0 |

## Verify the tables

From the repository root, verify the [fixed-window samples](compare-0.33.0.json) and all three rolling sets ([first](../rolling_buffer/refill.json), [second](../rolling_buffer/repeat.json), [third](../rolling_buffer/third.json)). Use Python 3.12. No server or Spider binary is required.

```sh
python3 -I -B benchmarks/sustained/run.py --verify benchmarks/sustained/compare-0.33.0.json
for set in refill repeat third; do
  python3 -I -B benchmarks/rolling_buffer/compare.py --verify "benchmarks/rolling_buffer/$set.json"
done
python3 -I -B benchmarks/sustained/compare_report.py
```

To measure the prototype, use a separate checkout of the 0.33.0 tag and run `git apply benchmarks/rolling_buffer/refill.patch` before building. Use [the sustained setup](README.md) with aiohttp 3.14.5 and lxml 6.2.1 and [the rolling setup](../rolling_buffer/README.md). Keep the server, toolchain and machine the same across both builds. Expect different times.
