# Spider and aiohttp on one local origin

Load one index and 999 linked pages. Keep the same origin, job count, requested headings, TLS verification and robots policy for both clients. [Check the 128 crawls](results.json) to see when the results change with page size and timing. The Python client uses aiohttp and lxml.

Spider finished first in **48 of 48** complete timing pairs. After startup, aiohttp led on the mixed workload at 16 jobs over both HTTP and HTTPS. The active throughput ratios there were 0.83 and 0.70. Spider used less sampled memory in all eight configurations. The memory runs were separate from the timing pairs. No trial recorded a cgroup quota hit.

## Throughput and memory

Each row uses six timing pairs and two separate memory pairs. Rates are medians of complete crawls, from process startup through exit. The ratio divides Spider's pages per second by Python's within each pair, then takes the median. A ratio above one favors Spider. The active ratio begins when the fixture sees the robots request. That leaves out much of the Python import time. Wins count complete crawls where Spider finished first.

| Pages | Transport | Jobs | Spider pages/s | Python pages/s | Ratio | Active ratio | Wins | Spider MiB | Python MiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Narrow | HTTP | 4 | 14,359 | 1,019 | 16.24 | 6.54 | 6/6 | 7.14 | 33.13 |
| Narrow | HTTP | 16 | 19,822 | 1,234 | 16.64 | 7.21 | 6/6 | 7.38 | 33.25 |
| Narrow | HTTPS | 4 | 5,711 | 963 | 6.56 | 3.24 | 6/6 | 13.64 | 33.71 |
| Narrow | HTTPS | 16 | 2,254 | 881 | 2.52 | 1.49 | 6/6 | 15.10 | 36.32 |
| Mixed | HTTP | 4 | 1,008 | 645 | 1.62 | 1.07 | 6/6 | 9.91 | 35.57 |
| Mixed | HTTP | 16 | 1,146 | 813 | 1.46 | 0.83 | 6/6 | 10.49 | 35.70 |
| Mixed | HTTPS | 4 | 930 | 526 | 1.77 | 1.20 | 6/6 | 20.77 | 38.37 |
| Mixed | HTTPS | 16 | 942 | 794 | 1.06 | 0.70 | 6/6 | 20.68 | 43.84 |

Memory columns show the median sampled peak proportional set size for the whole client process tree. The HTTPS measurement includes Spider's libcurl helper. The monitor reads each process separately and can miss short peaks. Two memory pairs give limited evidence about run-to-run variation.

Each client returned exactly 1,000 headings and made 1,001 requests including robots. Spider writes checked rows in discovery order. The Python client emits smaller records in completion order. The runner validates the same URL and heading pairs after sorting. These crawls use local HTTP/1.1 with no compression, a fixed 16-request window in Spider and a continuously refilled queue in Python. Performance on public sites can differ.

## Where the mixed crawl spent time

The server asked 43 of the 999 child handlers to wait 12 ms each and the other 956 to wait 1 ms. That adds up to 1,472 ms of requested service time before overlap. Actual waits can take longer. Each timing run records how many handlers were asleep together.

The figures below are **means in milliseconds** across six runs per client. Means let the four components add to the active time, subject to rounding.

| Transport × jobs | Client | Active | Waits per job | Partial | Gaps | Outside |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| HTTP × 4 | Spider | 982.5 | 427.1 | 377.9 | 165.5 | 11.9 |
| HTTP × 4 | aiohttp | 1079.1 | 422.2 | 317.1 | 223.7 | 116.0 |
| HTTP × 16 | Spider | 911.8 | 141.3 | 556.0 | 202.6 | 11.9 |
| HTTP × 16 | aiohttp | 729.9 | 111.5 | 421.7 | 74.7 | 121.9 |
| HTTPS × 4 | Spider | 1131.3 | 443.7 | 404.5 | 267.8 | 15.3 |
| HTTPS × 4 | aiohttp | 1207.3 | 429.1 | 388.4 | 241.1 | 148.7 |
| HTTPS × 16 | Spider | 1087.0 | 142.9 | 632.7 | 297.3 | 14.0 |
| HTTPS × 16 | aiohttp | 851.5 | 106.4 | 435.8 | 134.5 | 174.8 |

- **Waits per job** divides the sum of all measured sleep durations by the job count.
- **Partial** is unused delay capacity while some handlers are sleeping. For example, 2 ms with one of four handlers asleep contributes 0.5 ms to waits per job and 1.5 ms to partial.
- **Gaps** counts time with zero handlers sleeping between the first and last child waits.
- **Outside** covers the time from the robots request to the first child wait and from the last child wait until exit.

A request can be in flight while no handler is sleeping. Network writes, connection setup, client processing and server scheduling all affect these intervals. The histogram alone cannot distinguish those causes.

## Reproduce the tables

Follow [the runner instructions](README.md) for the fixture and versions. Use Python 3.12 from the repository root to recompute the saved rates and verify the mixed-workload table.

```sh
r=benchmarks/sustained_peer
python3 -IB "$r/run_peer.py" --verify "$r/results.json"
python3 -IB "$r/test_account.py"
python3 -IB "$r/account.py" "$r/results.json" --check "$r/RESULTS.md"
```
