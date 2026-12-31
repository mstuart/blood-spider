# Rolling HTTP on a server with no added delay

Fixed windows finished first in most rounds on this loopback server. If the responses arrive at about the same time, try `--jobs 4 --window 16` with `--rolling` off. If a slow response holds up the rest of the queue, [check the separate delayed-response trials](../window_tail/).

We compared optimized Linux builds from [0.29](https://github.com/mstuart/blood-spider/commit/932c350) and [0.30](https://github.com/mstuart/blood-spider/commit/d8d41f3) built with Blood 0.0.27. The later build reuses the first response buffer. Other source changes and host load can affect the results. This comparison cannot isolate the effect of that change.

| Child pages | Schedule | Elapsed ms | Active ms | Peak PSS KiB | Peak RSS KiB | CPU throttling events |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 960 × 8 kB | 0.29 rolling | 134.821 | 124.700 | 8,088 | 8,744 | 0 |
| 960 × 8 kB | 0.30 rolling | 104.151 | 100.368 | 8,156 | 8,772 | 0 |
| 960 × 8 kB | 0.30 fixed | 69.767 | 66.348 | 7,004 | 8,192 | 0 |
| 256 × 512 kB | 0.29 rolling | 203.705 | 201.166 | 15,517 | 16,070 | 18 |
| 256 × 512 kB | 0.30 rolling | 193.649 | 190.426 | 15,888 | 16,478 | 1 |
| 256 × 512 kB | 0.30 fixed | 158.362 | 152.823 | 16,559.5 | 17,260 | 2 |

Each row summarizes 12 fresh processes with four jobs and a window of 16. Time and memory are medians. CPU throttling events are totals. The active clock starts when the server receives the robots request. The elapsed clock includes startup. The proportional set size (PSS) sampler can miss short peaks. Linux reported peak resident set size (RSS).

On the smaller pages, 0.30 rolling finished ahead of 0.29 rolling in 8 of 12 rounds and ahead of 0.30 fixed in 1. On the larger pages the counts were 7 and 2. The two rolling builds used similar memory. The larger workload had uneven CPU throttling, so treat its timing differences cautiously.

All 72 crawls produced the expected ordered rows and used four connections. [Repeat the comparison](README.md) or verify the [recorded measurements](results.json) from the repository root.

```sh
python3 -I -B benchmarks/rolling_buffer/compare.py --verify benchmarks/rolling_buffer/results.json
```
