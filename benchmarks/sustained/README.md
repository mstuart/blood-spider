# Compare sustained crawls with large responses

[Compare 0.32 and a 0.33 prototype with fixed windows, rolling HTTP and the Python client](../sustained/COMPARE.md).

## Compare 0.17.1 and 0.15 on the same machine

Spider 0.17.1 used less peak memory than 0.15 in all 72 paired runs with 1.46 MB pages. It finished the 129-page HTTP crawl faster on the first six rounds and the twelve-round repeat. **HTTPS was slower in both comparisons of the 129-page workload.** The two versions split those 18 HTTPS races evenly. Their median paired elapsed time ratio was 1.019 for 0.17.1 divided by 0.15.

The table shows median **milliseconds / peak KiB** across six rounds. Lower is better. The clock starts before each CLI or Python process launches.

| Pages | Protocol | Spider 0.15 | Spider 0.17.1 | aiohttp + lxml |
| --- | --- | ---: | ---: | ---: |
| 1,000 | HTTP | 55.5 / 7,566 | 64.8 / 7,552 | 779.3 / 35,288 |
| 1,000 | HTTPS | 108.8 / 8,960 | 111.6 / 8,960 | 702.0 / 37,312 |
| 65 | HTTP | 67.0 / 18,122 | 66.9 / 16,662 | 445.9 / 37,902 |
| 65 | HTTPS | 116.7 / 16,896 | 142.7 / 16,896 | 412.8 / 41,510 |
| 17 | HTTP | 75.9 / 43,098 | 51.7 / 35,636 | 345.5 / 43,788 |
| 17 | HTTPS | 138.8 / 39,220 | 152.2 / 31,616 | 445.0 / 47,772 |
| 129 | HTTP | 392.4 / 51,000 | 308.0 / 46,160 | 1,050.8 / 44,754 |
| 129 | HTTPS | 725.5 / 39,344 | 858.4 / 31,616 | 1,235.4 / 48,230 |

In the 129-page repeat, HTTP took 269.4 ms on 0.15 and 239.2 ms on 0.17.1. HTTPS took 461.9 and 521.5 ms respectively. The 17-page medians reversed direction on both protocols in the repeat. Timing varies on this shared host. The 288 trials recorded no CPU quota throttling.

Both local release builds used the same 0.17.1 HTTPS helper. The [Python client](../field/peer_client.py) used aiohttp 3.14.5 and lxml 6.2.1. Spider returned the same URLs, headings and success flags as the Python client and finished faster on all eight median comparisons. The Python client emitted smaller records in completion order and used less peak memory on the 129-page HTTP run. This loopback comparison covers only these workloads and these clients.

[Download all samples](recheck-0.17.1.json) or verify the archive from the source checkout with Python 3.12. The verifier checks the fixture digests, build identifiers, counters, trial order, output hashes and medians. Use `--summary` to print the initial and repeat measurements.

```sh
python3 -I -B benchmarks/sustained/run.py --verify benchmarks/sustained/recheck-0.17.1.json --summary
```

## Check the integrated build

We compared local release builds of Spider 0.15 and 0.16 with a custom aiohttp and lxml client. Both Spider builds used the 0.16 HTTPS helper. The [288 samples](guarded.json) include six paired rounds across three readers and another 12 paired rounds across both Spider builds for medium and large pages. The run recorded no CPU quota throttling. We checked every URL, heading and success flag before reporting speed.

The 0.16 build reduced peak resident memory in **72 of 72 large-response pairs**. Timing depended on the protocol. For 129 pages, median HTTP elapsed time fell from 268.0 to 207.3 ms across six rounds, and from 263.7 to 232.9 ms on repeat. Over HTTPS it rose from 533.2 to 657.1 ms, and from 524.9 to 544.0 ms on repeat. A crawler that mostly uses HTTPS should measure its own workload before upgrading for speed.

The table shows median pages per second and median peak KiB for the first six rounds. It includes process startup. The Python client uses a custom schedule, emits smaller records and returns them in completion order. The comparison tests these local workloads only.

| Pages | Protocol | Spider 0.15 | Spider 0.16 | Python peer |
| --- | --- | ---: | ---: | ---: |
| 1,000 | HTTP | 19,586 / 8,218 | 19,996 / 8,014 | 2,187 / 30,716 |
| 1,000 | HTTPS | 10,340 / 8,960 | 12,497 / 8,960 | 1,902 / 32,896 |
| 65 | HTTP | 1,578 / 18,616 | 1,654 / 17,122 | 246 / 33,202 |
| 65 | HTTPS | 698 / 16,896 | 579 / 16,896 | 235 / 36,944 |
| 17 | HTTP | 234 / 43,404 | 395 / 35,846 | 69 / 38,892 |
| 17 | HTTPS | 198 / 39,756 | 119 / 31,616 | 56 / 43,804 |
| 129 | HTTP | 481 / 51,420 | 627 / 46,296 | 181 / 40,502 |
| 129 | HTTPS | 244 / 39,860 | 199 / 31,616 | 151 / 44,412 |

```sh
python3 -I -B benchmarks/sustained/run.py --verify benchmarks/sustained/guarded.json --summary
```

## Compare development builds

The prototype lowered peak resident memory in **all 80 paired HTTP and HTTPS runs with 1.46 MB child pages**. The sustained timing comparison changed direction on both protocols when we repeated it. Use these results to estimate memory savings on similar pages. Recheck speed on the target workload.

These are **development builds** of Spider 0.15.0 on a shared Linux x86-64 host with a four-CPU quota. The [archive](results.json) identifies each executable and the Python peer by SHA-256.

- `baseline` is the original build.
- `lean` moved decoded HTML into its page and transferred drained pages to the stream consumer when no state file needed them.
- `owned` added reuse of validated UTF-8 response buffers. The measured prototype tried this on short pages too. The integrated code leaves bodies below 16 KiB to the original decoder and bounds the scan for possible declarations. These numbers predate those guards.
- `peer` is the [fixture-specific Python client](../field/peer_client.py) with aiohttp 3.14.5 and lxml 6.1.1. It schedules each next URL when a worker becomes available and emits smaller records in completion order.

## Check the measurements

From the repository root, use Python 3.12 to verify the archive offline. Add `--summary` to print medians for each build, protocol and workload.

```sh
python3 -I -B benchmarks/sustained/run.py --verify
python3 -I -B benchmarks/sustained/run.py --verify --summary
```

Expect `Verified 400 HTTP and HTTPS crawls across 4 workloads`. The verifier regenerates the fixture bytes, checks the order and counters of every trial, compares output digests, recalculates rates and medians and checks the recorded archive digest. It does not need a browser, binaries, network access or third-party Python packages. The archive stores digests of the output. Only live runs can check the original rows and requests.

## Read the results

Each cell below shows **median pages per second / median peak KiB** over eight rounds, including client startup. The page count includes the index. The small pages are about 8 kB each. Medium pages are about 512 kB. The last two workloads use about 1.46 MB per child, one window of 16 children or eight windows of 16.

| Pages | Protocol | Baseline | Lean | Owned | Python peer |
| --- | --- | ---: | ---: | ---: | ---: |
| 1,000 small | HTTP | 16,663 / 8,288 | 15,690 / 7,566 | 15,105 / 7,754 | 1,751 / 30,720 |
| 1,000 small | HTTPS | 6,706 / 8,960 | 9,013 / 8,960 | 8,487 / 8,960 | 1,774 / 32,896 |
| 65 medium | HTTP | 1,164 / 19,076 | 1,107 / 18,082 | 1,180 / 16,940 | 164 / 33,062 |
| 65 medium | HTTPS | 464 / 16,896 | 559 / 16,896 | 529 / 16,896 | 130 / 37,130 |
| 17 large | HTTP | 253 / 43,264 | 271 / 42,212 | 311 / 35,832 | 64 / 39,072 |
| 17 large | HTTPS | 133 / 39,906 | 114 / 37,720 | 129 / 31,616 | 53 / 43,054 |
| 129 large | HTTP | 406 / 50,838 | 369 / 48,610 | 372 / 45,638 | 157 / 39,900 |
| 129 large | HTTPS | 208 / 40,020 | 265 / 37,658 | 273 / 31,616 | 145 / 44,016 |

The [earlier body comparison](../bodies/) saw higher median elapsed time on the single window of large pages. In this comparison the median changed from 67.7 to 54.8 ms over HTTP and from 128.1 to 132.5 ms over HTTPS. The prototype finished first in four of eight pairs on each protocol.

The sustained workload transferred 186,630,260 bytes of documents. Measuring from the arrival of the robots request through client exit gives 412, 375 and 211 pages/s over HTTP for baseline, owned and peer. The same measure gives 213, 284 and 192 pages/s over HTTPS. The Python peer used less peak memory than either of these Spider builds on sustained HTTP.

The `repeat` block ran 12 more baseline and owned pairs per protocol on the medium and both large workloads. On the sustained workload, median elapsed time fell from 299.5 to 277.8 ms on HTTP and rose from 499.2 to 578.0 ms on HTTPS. Median peak memory fell from 51,820 to 46,156 KiB on HTTP and from 40,036 to 31,616 KiB on HTTPS.

## Compare local builds

Use Linux, Python 3.12, OpenSSL, two [Spider builds](../../docs/pages/start.md#build-the-cli) with window support and a compatible [HTTPS worker](../../pool/README.md#build-and-verify-the-worker). Install the peer dependencies in a virtual environment.

```sh
python3 -m venv /tmp/spider-peer
/tmp/spider-peer/bin/python -m pip install aiohttp==3.14.5 lxml==6.1.1
/tmp/spider-peer/bin/python -I -B benchmarks/sustained/run.py \
  --baseline /path/to/before/spider --spider /path/to/after/spider \
  --pool ./spider-pool > local.json
python3 -I -B benchmarks/sustained/run.py --verify local.json --summary
```

Your candidate appears as `owned`. Add `--lean /path/to/intermediate/spider` to include an intermediate build and reproduce the four-way schedule. The runner rotates each case through each position once in the `forward` block and repeats in reverse order in `reverse`. Each block uses three rounds without the intermediate build or four with it. The separate `repeat` block always compares the baseline and candidate. All rounds count, including the first. Timing never determines success.

## What each run measures

The [loopback fixture](../bodies/fixture.py) serves uncompressed HTTP/1.1 responses without artificial delay. HTTPS uses a temporary local certificate authority with verification enabled. All clients fetch robots first, discover children from the index, skip a denied path and a duplicate fragment link, reuse four connections and extract one heading per page. Spider uses four jobs and a 16-page window with zero delay and no retries.

The runner checks every URL, heading and success flag, compares sorted records across clients and requires exact discovery order and identical output bytes across Spider builds. It checks request counts and paths for each trial. Digests are comparable within one block, protocol and workload because the server chooses a fresh port for each group.

[The launcher](timing.py) times client startup through process exit (`ms`, `pps`). This includes Python imports and first-connection setup. The `active_ms` and `active_pps` fields start when the server receives the robots request. Linux `wait4` provides user plus system time (`cpu_ms`), minor faults (`faults`) and the largest individual peak resident size (`rss_kib`) among the client and its reaped children. It excludes the fixture and does not add the HTTPS worker's memory to Spider's. The synthetic bodies and loopback transport limit how well the results predict public-site performance.
