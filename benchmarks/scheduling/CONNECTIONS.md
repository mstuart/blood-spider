# Choose a connection strategy for streaming HTTP

Start with fixed windows for small pages. Try `--rolling` when a few slow responses keep the other requests waiting. For larger responses try `--rolling-per-worker`. Compare both throughput and CPU on your own sites.

## Same build, three settings

These [144 recorded crawls](connections.json) use a single optimized Spider 0.36.0 Linux x86-64 binary. Each row below shows median elapsed time in milliseconds over 12 rounds. The last two columns count rounds in which one connection per worker finished sooner.

| Child responses | Fixed | Shared pool | Per worker | Faster than shared | Faster than fixed |
| --- | ---: | ---: | ---: | ---: | ---: |
| 960 × 8 kB | 66.4 | 126.5 | 143.2 | 5/12 | 2/12 |
| 256 × 512 kB | 186.6 | 297.7 | 145.5 | 12/12 | 10/12 |
| 64 equal delays | 165.3 | 179.8 | 178.9 | 7/12 | 2/12 |
| 64 with four slow | 343.5 | 224.5 | 210.7 | 8/12 | 12/12 |

On 512 kB pages, the median within-round ratio of per-worker to shared elapsed time was 0.412. The ratio against fixed windows was 0.712. The timing advantage came with a cost. Per-worker CPU exceeded fixed-window CPU in nine of 12 rounds. On small pages fixed windows won on both elapsed time and CPU. The ordering of the two rolling modes changed between experiments on small pages and on pages with uneven delays.

Read each triple below in the same order as the timing columns. CPU and first child latency are in milliseconds. Peak resident memory comes from Linux `wait4` in KiB. The launcher can set a floor on the reported peak, especially on small pages.

| Children | CPU | First child | Peak memory |
| --- | ---: | ---: | ---: |
| Small | 44.6 / 128.7 / 150.3 | 5.9 / 7.2 / 8.1 | 10,368 / 10,368 / 10,368 |
| Medium | 175.4 / 381.0 / 186.5 | 30.3 / 13.1 / 8.5 | 18,044 / 16,406 / 15,672 |
| Equal delays | 11.4 / 30.0 / 27.7 | 43.1 / 14.7 / 17.3 | 10,368 / 10,368 / 10,368 |
| Four slow | 15.2 / 28.5 / 22.2 | 23.9 / 9.1 / 9.7 | 10,368 / 10,368 / 10,368 |

The benchmark uses [four local workloads](README.md#run-the-comparison), four jobs, a 16-page window, no retries or added client delay, and one new process per crawl. Each round rotates the order of the three schedules. All six permutations occur twice. We checked the ordered output, requests, connection counts and delays without a memory sampler. One medium round recorded a CPU quota event. We kept it. The timer includes process startup and shutdown. Absolute times varied across trials on this shared four-CPU host. These measurements cover plain HTTP on loopback. They do not establish a ranking for TLS, public networks or other machines.

## Why worker choice matters

Our first prototype gave workers separate connections and a shared task queue. It could open a new connection at every depth of a single-link chain. The second assigned work to the first free worker in a stable order. With 16 jobs over 12 depths, the revised design used one, two and three connections for peak widths of one, two and three. The [reuse tests](../../scripts/rolling_workers.py) also cover cross-origin links, response limits, cancellation and output order.

Both prototypes started from Spider 0.34.0 and used the `--rolling` flag. Each trial below includes **144 crawls**. Every cell gives the median elapsed time for the original shared pool followed by the prototype in milliseconds. The count shows how often the prototype finished sooner in 12 pairs. The reports also include fixed windows on each prototype. Concurrent background work varied between trials. Compare within each trial.

| Prototype | Small | Medium | Equal delays | Four slow |
| --- | ---: | ---: | ---: | ---: |
| [Shared queue](first.json) | 120.0 / 78.1 (11) | 182.3 / 102.0 (12) | 195.3 / 175.4 (10) | 264.7 / 258.5 (4) |
| [Stable worker order](slots.json) | 99.5 / 86.7 (9) | 170.4 / 92.4 (12) | 178.6 / 177.0 (5) | 201.3 / 223.0 (3) |

To reconstruct either prototype, apply [first.patch](first.patch) or [slots.patch](slots.patch) with `git apply --unidiff-zero` to a clean 0.34.0 checkout. Use a separate checkout for each. Run the [two-build comparison](README.md) from the current checkout.

## Did the existing shared pool slow down?

We repeated the [paired comparison](paired.py) with the shared `--rolling` mode in Spider 0.35 and 0.36. The third run in each round used fixed windows in 0.36. Each [trial](shared35.json) covered 144 HTTP crawls. The first overlapped local builds and browser tests. The [repeat](shared36.json) ran alongside one offline dataset screen. The CPU quota counter advanced in 30 of 48 rounds in the first trial and in none during the repeat.

Each ratio divides elapsed time for 0.36 by the time for 0.35 in the same round and takes the median. A value under 1 favors 0.36. The count in parentheses gives the number of rounds out of 12 where 0.36 finished sooner.

| Profile | First trial | Repeat |
| --- | ---: | ---: |
| Small | 0.846 (7) | 1.045 (5) |
| Medium | 0.899 (8) | 0.893 (9) |
| Uniform delay | 0.982 (7) | 1.012 (4) |
| Sparse delays | 1.080 (3) | 1.017 (5) |

The shared pool finished sooner on medium responses in most rounds of both trials. For small responses the direction changed. On sparse delays 0.36 tended to trail 0.35, although in the repeat it still beat fixed windows in all 12 rounds. The two builds differ in more than connection handling. These trials cannot isolate the cost of a single change.

## Repeat or check the measurements

Run the following commands from the repository root on Linux with Python 3.12 and a release binary. The live run creates a new file. The verification commands use saved reports and no network access.

```sh
r=benchmarks/scheduling
python3 -IB "$r/connections.py" --spider ./spider --run /tmp/connections.json
python3 -IB "$r/connections.py" --verify "$r/connections.json"
python3 -IB "$r/paired.py" --verify "$r/shared35.json"
python3 -IB "$r/paired.py" --verify "$r/shared36.json"
python3 -IB "$r/paired.py" --verify "$r/first.json"
python3 -IB "$r/paired.py" --verify "$r/slots.json"
python3 -IB scripts/rolling_workers.py ./spider --require-reuse --per-worker
```
