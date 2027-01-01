# Does a shared file help rolling HTTPS?

For large pages on a trusted Linux host, start with four request slots and a window of four. On [the recorded loopback run](results.json), a memory-backed file improved paired throughput by 1.53× for 512 KiB pages and 1.81× for 1.8 MiB pages compared with the pipe. Both won ten of ten rounds. With 8 KiB pages, the smaller window split the wins and the larger one lost six of ten rounds. These small bodies still travel through the pipe.

With 1.8 MiB pages, the store and a window of 16 had the highest median throughput. That combination also had the highest peak sampled memory. The client and helper reached 46.92 MiB together, compared with 31.62 MiB with the pipe and 41.94 MiB for Python. A window of four with the store used 25.17 MiB at a cost of about 45 pages per second compared with the larger shared window.

## Results on a shared Linux worker

| Child | Client | Wall ms | CPU ms | Pages/s | Steady/s | Peak PSS MiB | Wall vs. pipe | Steady vs. pipe | Wall vs. peer | Steady vs. peer |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 KiB | pipe4 | 40.93 | 31.96 | 1594.21 | 4240.00 | 14.31 | — | — | 6.86 (10/10) | 1.85 (8/10) |
| 8 KiB | store4 | 41.17 | 32.78 | 1599.01 | 3585.36 | 14.26 | 1.01 (5/10) | 1.00 (5/10) | 6.38 (10/10) | 1.47 (8/10) |
| 8 KiB | pipe16 | 36.28 | 31.36 | 1791.75 | 6102.65 | 14.39 | — | — | 6.75 (10/10) | 2.36 (10/10) |
| 8 KiB | store16 | 42.74 | 32.74 | 1521.08 | 5013.31 | 14.29 | 0.91 (4/10) | 0.94 (4/10) | 6.61 (10/10) | 2.44 (9/10) |
| 8 KiB | peer | 282.42 | 275.42 | 230.16 | 2481.06 | 26.71 | — | — | — | — |
| 512 KiB | pipe4 | 122.58 | 133.62 | 530.27 | 691.61 | 18.31 | — | — | 3.07 (10/10) | 1.34 (7/10) |
| 512 KiB | store4 | 68.51 | 60.12 | 949.24 | 1638.03 | 17.34 | 1.53 (10/10) | 2.24 (10/10) | 5.09 (10/10) | 2.98 (10/10) |
| 512 KiB | pipe16 | 132.90 | 130.31 | 489.22 | 646.84 | 19.07 | — | — | 3.44 (10/10) | 1.45 (7/10) |
| 512 KiB | store16 | 82.74 | 82.30 | 787.10 | 1303.84 | 23.52 | 1.43 (9/10) | 1.90 (10/10) | 4.70 (9/10) | 2.61 (10/10) |
| 512 KiB | peer | 403.50 | 399.93 | 161.17 | 483.17 | 32.65 | — | — | — | — |
| 1.8 MiB | pipe4 | 352.98 | 366.16 | 184.24 | 200.99 | 29.57 | — | — | 2.34 (9/10) | 1.37 (7/10) |
| 1.8 MiB | store4 | 191.96 | 178.28 | 338.63 | 400.15 | 25.17 | 1.81 (10/10) | 1.96 (10/10) | 4.02 (10/10) | 2.91 (10/10) |
| 1.8 MiB | pipe16 | 446.97 | 512.09 | 145.47 | 159.88 | 31.62 | — | — | 1.72 (9/10) | 1.18 (8/10) |
| 1.8 MiB | store16 | 169.57 | 204.24 | 383.34 | 476.37 | 46.92 | 2.89 (10/10) | 2.85 (10/10) | 4.73 (10/10) | 3.90 (10/10) |
| 1.8 MiB | peer | 784.09 | 780.24 | 82.92 | 132.47 | 41.94 | — | — | — | — |

`pipe4` and `pipe16` are the default rolling transport with windows of four and sixteen. `store4` and `store16` set `SPIDER_POOL_MEMFD=2` with the same windows. The peer uses Python 3.12.14, aiohttp 3.14.5 and lxml 6.1.1. All clients used four request slots on the same three logical CPUs. A separate validation job shared the host. These results describe one local run with fresh processes. They cannot predict network latency or the cost of reusing a running Python process.

## What the runner checks

Each client fetches one seed, its 64 children and the robots policy over loopback HTTPS. The [observer and fixtures](../small_rolling/README.md) check the 66 requests, 65 URL and heading pairs, output bytes, and exit status. Spider emits checked records in discovery order. The Python client emits smaller records in completion order.

The [runner](run.py) checks the transport for each Spider setting at each size before measuring. The ten timing rounds balance order and immediate predecessors. Two separate memory rounds reverse the order. Together that gives 12 protocol checks and 180 measured crawls.

- **Pages/s** includes startup through exit. **Steady/s** measures the last 63 children after the first child arrives. Buffering can affect this short interval.
- **CPU ms** measures CPU time across the process tree. **Peak PSS** sums proportional resident memory across the client and its descendants at each sample. A 5 ms sampling interval can miss short peaks.
- The table reports medians. Each ratio compares the two clients within a round before taking the median. Values above one favor the row’s client. Parentheses show wins out of ten.

## Reproduce the comparison

Check the results with the Python standard library. To run the clients, use Linux with OpenSSL, the Python packages above and the [matching native helper](../../pool/README.md#build-and-verify-the-worker). The host must support [memory-backed transfers](../../pool/README.md#opt-in-to-memory-backed-window-transfers-on-linux). Use a new output path.

```sh
d=benchmarks/rolling_store
python3 -IBS "$d/test.py"
python3 -IBS "$d/run.py" --verify "$d/results.json"
python3 -IB "$d/run.py" --spider ./spider --pool ./spider-pool --smoke
python3 -IB "$d/run.py" --spider ./spider --pool ./spider-pool --run local.json
```
