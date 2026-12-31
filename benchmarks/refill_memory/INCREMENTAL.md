# Should I stream HTTPS responses from the helper?

Try [rolling output](../../docs/rolling.md) on larger responses if the consumer can handle partial results. With 256 child pages of about 512 kB each, Spider used 17.3 MiB across the CLI and helper at the median sampled peak, down from 48.0 MiB. It also finished sooner in all six rounds. With 960 child pages of about 8 kB each, memory use barely changed and the median command took 28 ms longer. The default still buffers one window.

## Compare the same build with and without `--rolling`

We ran 36 fresh clients against a local HTTPS server on Linux. Each requested the robots file, an index and all allowed children using four connections and no added delays. Both Spider 0.28.0 settings used four jobs, `--window 64`, `--stream --css h1` and `SPIDER_POOL_MEMFD=0`. Their output bytes matched within each workload. The Python client emitted smaller records in completion order. We checked its URLs and headings after sorting.

Every client ran once in each of the six possible orders. The first table gives medians over all six trials, except for CPU throttles, which count events across the six trials. Elapsed time includes process startup. Active time starts at the robots request. Both end at process exit. Tree PSS apportions shared resident pages and sums the clients in one sweep. Peak RSS is the largest individual high-water mark. Complete samples count sweeps covering every client process.

| Children | Client | Elapsed (ms) | Active (ms) | Tree PSS (MiB) | Peak RSS (MiB) | Complete samples | CPU throttles |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 960 | Window 64 | 131.43 | 107.28 | 14.5 | 9.1 | 12.0 | 0 |
| 960 | Window 64 with rolling output | 159.46 | 126.44 | 14.2 | 9.1 | 16.0 | 0 |
| 960 | aiohttp + lxml | 558.90 | 367.18 | 31.2 | 36.4 | 64.5 | 0 |
| 256 | Window 64 | 486.55 | 467.63 | 48.0 | 39.2 | 47.0 | 0 |
| 256 | Window 64 with rolling output | 314.69 | 300.00 | 17.3 | 11.2 | 33.0 | 0 |
| 256 | aiohttp + lxml | 814.94 | 610.66 | 35.4 | 40.9 | 84.5 | 0 |

| Children | Metric | Median ratio | Lower with rolling output |
| ---: | --- | ---: | ---: |
| 960 | Peak sampled memory | 0.977 | 6 of 6 |
| 960 | Elapsed time | 1.190 | 2 of 6 |
| 960 | Active time | 1.232 | 3 of 6 |
| 256 | Peak sampled memory | 0.359 | 6 of 6 |
| 256 | Elapsed time | 0.626 | 6 of 6 |
| 256 | Active time | 0.618 | 6 of 6 |

The second table pairs each rolling measurement with its buffered counterpart in the same round and divides rolling by buffered. Values below 1 favor rolling. The median ratio can differ from the ratio of medians.

Sampling every 5 ms plus the time needed to read process statistics can miss brief peaks. The monitor and server share the host with the clients. These numbers describe this fixture on one machine. Public sites, larger jobs and slow output streams can behave differently.

[Repeat the comparison](README.md) or inspect the [raw samples, binary digests and dependency versions](incremental.json). Run the offline verification with `python3 -I -B benchmarks/refill_memory/measure.py --verify benchmarks/refill_memory/incremental.json` from the repository root.
