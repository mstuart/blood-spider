# When to use rolling HTTP

Keep fixed windows for fast, uniform responses if you care about total time or CPU. Try `--rolling` if a few slow pages hold up the next request window. On the same set of 64 pages with four slow responses, rolling finished first in all eight unsampled pairs. It also delivered the first child sooner when all pages had the same delay.

## Compare whole crawls

Read each pair as **fixed / rolling**. Each value is the median of eight fresh processes with memory sampling off. The ratio is the median of the eight rolling times divided by their paired fixed times. It can differ from the ratio of the two medians. A value below one favors rolling.

| Children | Median time (ms) | Paired ratio | Rolling faster | First child (ms) | CPU (ms) | Peak RSS (KiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 960 × 8 kB | 55.2 / 95.2 | 1.622 | 1/8 | 5.3 / 6.4 | 42.8 / 114.6 | 10,368.0 / 10,368.0 |
| 256 × 512 kB | 132.3 / 167.7 | 1.264 | 2/8 | 14.1 / 8.5 | 126.5 / 236.7 | 17,182.0 / 14,964.0 |
| 64 uniform | 168.4 / 171.2 | 1.002 | 4/8 | 45.2 / 16.7 | 11.9 / 23.3 | 10,368.0 / 10,368.0 |
| 64 with four slow | 346.6 / 228.7 | 0.642 | 8/8 | 70.9 / 11.6 | 15.4 / 32.0 | 10,368.0 / 10,368.0 |

The first child is the first complete child row observed on the output pipe. On medium pages, rolling delivered that row earlier and reduced median peak RSS by about 2.2 MiB. It took longer overall and consumed more CPU. Peak RSS comes from Linux `wait4`. Repeated identical peaks on small workloads can reflect the process launcher's resident memory. Don't infer equal allocation costs from those ties.

## Compare the same total server delay

Each workload requested 576 ms of sleep. The uniform server delayed each response by 9 ms. The other server delayed four responses by 99 ms each and the other 60 by 3 ms each. Slow positions varied by round. All four calls in a round used the same positions.

| Children | Service time (ms) | Idle capacity | Voluntary switches | Involuntary switches |
| --- | ---: | ---: | ---: | ---: |
| 64 uniform | 159.8 / 162.0 | 7.5% / 9.1% | 32.0 / 305.5 | 3.0 / 24.5 |
| 64 with four slow | 339.8 / 214.3 | 56.6% / 31.4% | 52.5 / 338.0 | 0.0 / 9.5 |

Idle capacity measures how much of the four available handler slots went unused between the first child request and the last response becoming ready. It includes gaps for transfer and client processing. With four slow responses, rolling cut that share by about 25 percentage points. With equal delays the gap was small. The switch counts include the entire client process. They rise with rolling on these profiles, but they don't isolate the source of the extra CPU cost.

## Check the cost of sampling

The [earlier rolling comparison](../sustained/COMPARE.md#rolling-http) used a memory sampler. We repeated each pair with the sampler running. The overhead columns divide monitored time by plain time within a round. A ratio below one means the monitored run finished sooner. Ordering and host noise can affect either run.

| Children | Fixed overhead ratio | Rolling overhead ratio | Rolling / fixed with sampler | Plain quota events | Sampled quota events |
| --- | ---: | ---: | ---: | ---: | ---: |
| 960 × 8 kB | 0.937 | 0.928 | 1.606 | 0 | 0 |
| 256 × 512 kB | 1.087 | 1.106 | 1.227 | 0 | 0 |
| 64 uniform | 1.026 | 1.030 | 1.017 | 0 | 0 |
| 64 with four slow | 0.994 | 1.063 | 0.684 | 0 | 0 |

The sampler changed the measured ratios. It didn't explain why rolling was slower on the two workloads without added delays. Neither block recorded a CPU quota event on the four-CPU cgroup. These HTTP results on loopback don't estimate production throughput or HTTPS performance.

## Reproduce the result

We built optimized Spider 0.33.0 from [6ab4661](https://github.com/mstuart/blood-spider/commit/6ab4661) on Linux x86-64 with Blood 0.0.27. Each client used four jobs, a window of 16 and streaming JSONL. All 128 crawls passed the request, connection and ordered output checks. The [report](results.json) records the executable digest, timings, output digests and handler intervals. Follow the [run instructions](README.md) to repeat the experiment or check the stored report.

```sh
python3 -I -B benchmarks/scheduling/schedule.py --verify benchmarks/scheduling/results.json
```
