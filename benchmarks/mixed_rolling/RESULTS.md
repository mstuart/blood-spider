# Keep concurrent requests moving on mixed pages

At 16 jobs, Spider 0.40.0 with `--rolling` processed pages at **2.08 times the Python client's active rate on HTTP** and **1.96 times on HTTPS**. With a fixed window of 16 pages, Spider trailed the Python client on both protocols after startup. The [128 crawls](results.json) used the same headings and URLs as the [earlier comparison](../sustained_peer/RESULTS.md).

## Choose a schedule

Try [rolling output](../../docs/rolling.md) for pages with different response times when you can handle partial results. The option requires streaming, zero retries and zero configured delay. Use these settings only where allowed. A positive robots delay still takes priority.

- **HTTP with 16 jobs** used `--window 16 --rolling`. The median paired active rate was 2.97 times the fixed-window rate at the same concurrency. CPU time rose from 167 to 239 ms per crawl.
- **HTTPS with 16 jobs** used `--window 64 --rolling` and the [HTTPS helper](../../pool/). A window of 64 without rolling already achieved 1.77 times the Python rate. Adding rolling to that window lifted the active rate by another 6% in paired comparisons. Most of the improvement came from the larger window.
- **HTTPS with four jobs** had the highest median Spider rate with a fixed window of 64. In eight paired trials, rolling and fixed at that window size were close. Test both on your site.

Keep a smaller window when you need to limit the size of a batch. A late failure can leave earlier rows on standard output in rolling mode. Check the exit status before accepting a complete result.

## Compare 1,000-page runs

Each row shows medians over eight trials. Rates in the comparison columns are medians of within-round ratios. They can differ from dividing the two displayed rates. An active win means Spider was faster than Python in that same round after excluding startup. In the last column, compare rolling to fixed at the same window size and `fixed64` to `fixed16`.

| Transport × jobs | Client | Pages/s | Active pages/s | Startup ms | CPU ms | vs. Python | Active vs. Python | Active wins | Active vs. fixed |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| HTTP × 4 | fixed16 | 1,231 | 1,234 | 2.7 | 127.9 | 1.46 | 0.91 | 3/8 | — |
| HTTP × 4 | rolling16 | 1,724 | 1,740 | 2.8 | 242.1 | 2.01 | 1.35 | 7/8 | 1.41 |
| HTTP × 4 | private16 | 1,765 | 1,775 | 2.9 | 225.3 | 1.99 | 1.34 | 7/8 | 1.47 |
| HTTP × 4 | peer | 834 | 1,359 | 396.7 | 977.4 | — | — | — | — |
| HTTP × 16 | fixed16 | 1,283 | 1,300 | 3.5 | 166.5 | 1.30 | 0.74 | 1/8 | — |
| HTTP × 16 | rolling16 | 3,699 | 3,740 | 2.9 | 238.9 | 3.50 | 2.08 | 7/8 | 2.97 |
| HTTP × 16 | private16 | 3,014 | 3,062 | 3.9 | 257.3 | 3.30 | 1.90 | 8/8 | 2.65 |
| HTTP × 16 | peer | 980 | 1,661 | 416.8 | 997.9 | — | — | — | — |
| HTTPS × 4 | fixed16 | 1,030 | 1,053 | 23.6 | 270.9 | 1.44 | 0.89 | 2/8 | — |
| HTTPS × 4 | fixed64 | 1,427 | 1,457 | 15.9 | 262.8 | 1.95 | 1.19 | 7/8 | 1.43 |
| HTTPS × 4 | rolling64 | 1,345 | 1,391 | 18.4 | 338.2 | 1.79 | 1.18 | 7/8 | 1.02 |
| HTTPS × 4 | peer | 751 | 1,178 | 474.9 | 1146.0 | — | — | — | — |
| HTTPS × 16 | fixed16 | 1,261 | 1,286 | 15.6 | 256.8 | 1.33 | 0.86 | 2/8 | — |
| HTTPS × 16 | fixed64 | 2,351 | 2,469 | 17.4 | 218.6 | 2.54 | 1.77 | 8/8 | 1.94 |
| HTTPS × 16 | rolling64 | 2,581 | 2,701 | 17.5 | 221.8 | 2.96 | 1.96 | 8/8 | 1.06 |
| HTTPS × 16 | peer | 906 | 1,460 | 446.7 | 1091.2 | — | — | — | — |

Spider finished first in all 96 full-process pairs. These pairs share 32 Python runs. The active rate starts at the server's first robots request, after Python's imports and the initial TLS handshake, and includes shutdown. Both clients must return every expected heading and URL. Spider writes checked results in discovery order. The Python client writes smaller rows in completion order.

### Where the time went

At 16 HTTP jobs, the mean time with no child request in its simulated wait fell from 131 to 34 ms between the first and last child waits. On HTTPS it fell from 159 to 41 ms when switching from `fixed16` to `rolling64`. The [timing method](../sustained_peer/RESULTS.md) observes the fixture's delays. The gaps can include response writes, client processing and scheduling. They do not directly measure idle sockets.

In [32 separate HTTPS runs](POOL.md), the only change was which helper Spider used. All the runs in the table above use the updated helper for HTTPS. Each used at most 16 connections, and none recorded a CPU quota event.

## Repeat the comparison

Follow the [Linux instructions](README.md#run-the-comparison). The report used the release build at [c93134c](https://github.com/mstuart/blood-spider/commit/c93134c), Python 3.12.14, aiohttp 3.14.5, lxml 6.2.1 and libcurl 8.14.1 on Linux x86-64. The server delayed 43 of the 999 child responses by 12 ms and the others by 1 ms. Timing includes local scheduling noise. This single-origin, one-field fixture does not estimate throughput on remote sites, with JavaScript rendering or with rate limits.

From the repository root, verify both tables and their raw reports without a network connection or external Python packages.

```sh
python3 -IBS benchmarks/mixed_rolling/tables.py
```
