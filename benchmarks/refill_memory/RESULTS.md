# Which request window should I use?

Start at 16 with four jobs. Try [rolling HTTP](../../docs/rolling.md) or [a larger HTTPS window](../../docs/https.md#refill-a-larger-https-window) if a few slow responses delay the rest of the crawl. In this loopback experiment both options cut elapsed time in every paired trial with uneven delays. On small pages without added delay, rolling nearly doubled elapsed time. Keep a smaller HTTPS window when memory is tight.

For HTTPS clients on Spider 0.28 or later, see [how rolling output affects memory use at window 64](INCREMENTAL.md).

We ran 144 fresh processes on Linux with four CPUs, an optimized Spider 0.27.0 build, Python 3.12, aiohttp 3.14.5 and lxml 6.2.1. We disabled the optional memory store on HTTPS. Each row reports medians across six runs. Every ordering of the three clients ran once. Quota events count CPU throttling across all six runs. Results include the cost of a local server and depend on the host. Python emits shorter records in completion order. Spider validates each field and preserves discovery order.

## Four slow pages out of 64

Each client fetched robots rules, an index and 64 child pages. Uniform delays were 9 ms per child. With uneven delays four children took 99 ms each and the other 60 took 3 ms each. We shuffled the slow positions by round and used the same order for all three clients. Both schedules request 576 ms of server sleep.

Command time includes startup through process exit. Service time starts with the first child request and ends when the last response is ready to write. It includes idle gaps between requests.

| Protocol | Delay | Client | Command (ms) | Service (ms) | Quota events |
| --- | --- | --- | ---: | ---: | ---: |
| HTTP | Uniform | Window 16 | 172.51 | 162.79 | 0 |
| HTTP | Uniform | Rolling | 177.46 | 167.46 | 0 |
| HTTP | Uniform | aiohttp + lxml | 691.09 | 160.00 | 0 |
| HTTP | Four slow | Window 16 | 342.18 | 337.02 | 0 |
| HTTP | Four slow | Rolling | 214.70 | 204.52 | 0 |
| HTTP | Four slow | aiohttp + lxml | 661.26 | 197.23 | 0 |
| HTTPS | Uniform | Window 16 | 197.37 | 170.28 | 0 |
| HTTPS | Uniform | Window 64 | 188.69 | 163.05 | 0 |
| HTTPS | Uniform | aiohttp + lxml | 676.89 | 171.62 | 0 |
| HTTPS | Four slow | Window 16 | 373.42 | 342.08 | 0 |
| HTTPS | Four slow | Window 64 | 243.86 | 211.96 | 0 |
| HTTPS | Four slow | aiohttp + lxml | 780.98 | 213.12 | 0 |

On the uneven schedules, Spider crossed all 18 boundaries between groups of 16 before earlier requests finished. Window 16 crossed none. The Python client had a shorter service span than rolling HTTP in four of six rounds. With HTTPS, window 64 and Python each finished the service phase sooner in three rounds. These results leave the service ranking uncertain. Spider finished the entire command sooner than Python in all 24 pairs using the new options.

[Review the server traces for HTTP](../window_tail/rolling.json) and [HTTPS](../window_tail/wider.json). See [how to rerun these trials](../window_tail/README.md).

## Sustained speed and memory

The 960-child workload uses roughly 8 kB per page. The 256-child workload uses roughly 512 kB per page. Neither adds delays. Active time runs from the robots request to process exit. Divide the number of output pages, including the index, by median active seconds for pages per second. This clock still includes parsing and shutdown. Both clocks include monitoring overhead.

| Children | Protocol | Client | Command (ms) | Active (ms) | Pages/s | Tree PSS (MiB) | Peak RSS (MiB) | Samples | Quota events |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 960 | HTTP | Window 16 | 51.99 | 49.19 | 19536.9 | 6.8 | 7.9 | 9.5 | 0 |
| 960 | HTTP | Rolling | 101.45 | 96.27 | 9981.9 | 7.9 | 8.6 | 13.0 | 0 |
| 960 | HTTP | aiohttp + lxml | 573.57 | 339.74 | 2828.7 | 30.0 | 34.4 | 69.5 | 0 |
| 960 | HTTPS | Window 16 | 111.47 | 92.33 | 10408.5 | 13.4 | 8.8 | 11.5 | 0 |
| 960 | HTTPS | Window 64 | 108.75 | 85.12 | 11290.5 | 14.1 | 9.1 | 11.5 | 0 |
| 960 | HTTPS | aiohttp + lxml | 506.56 | 311.18 | 3088.2 | 31.7 | 36.4 | 63.5 | 0 |
| 256 | HTTP | Window 16 | 162.82 | 159.99 | 1606.3 | 16.1 | 16.8 | 19.0 | 0 |
| 256 | HTTP | Rolling | 182.81 | 180.31 | 1425.3 | 15.3 | 15.7 | 24.0 | 0 |
| 256 | HTTP | aiohttp + lxml | 680.19 | 428.07 | 600.4 | 32.6 | 37.2 | 76.5 | 0 |
| 256 | HTTPS | Window 16 | 424.14 | 397.60 | 646.4 | 29.4 | 16.5 | 44.5 | 0 |
| 256 | HTTPS | Window 64 | 333.39 | 313.20 | 820.6 | 47.7 | 38.8 | 35.0 | 0 |
| 256 | HTTPS | aiohttp + lxml | 789.64 | 590.08 | 435.5 | 36.2 | 41.0 | 89.5 | 0 |

Peak process-tree PSS estimates memory across the whole client including any helper. RSS is the largest individual resident high-water mark. Samples counts complete observations of the process tree per run. Sampling can miss short peaks.

On medium HTTPS pages, increasing the window reduced median elapsed time from 424 to 333 ms and increased sampled memory from 29.4 to 47.7 MiB. The Python client used 36.2 MiB. Window 64 holds more replies in the CLI. It can also hit the 32 MiB combined body limit. Use smaller windows for larger responses.

[Inspect the raw samples](results.json) or [repeat the experiment](README.md). From this directory, check all three reports with `sha256sum -c SHA256SUMS`. To recompute the summaries from the repository root, run the following commands.

```sh
python3 -I -B benchmarks/window_tail/run.py --verify benchmarks/window_tail/rolling.json
python3 -I -B benchmarks/window_tail/run.py --verify benchmarks/window_tail/wider.json
python3 -I -B benchmarks/refill_memory/measure.py --verify benchmarks/refill_memory/results.json
```
