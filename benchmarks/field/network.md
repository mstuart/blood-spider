# Compare sustained HTTP and HTTPS crawls

Run from the repository root on Linux with Python 3.11+, OpenSSL, a built Spider executable and the [HTTPS helper](../../docs/https.md). Replace the old binary path with a trusted 0.11.0 build.

```sh
python3 benchmarks/field/network.py \
  --old /path/to/spider-0.11.0 --current ./spider --pool ./spider-pool \
  --pages 1000 --jobs 4 --rounds 3 > /tmp/network.json
```

Each trial streams one crawl at depth one from a fresh process. The seed links to every child and includes one duplicate and one robots-disallowed URL. Each child has a unique heading and about 8 KiB of HTML. The server adds 2 ms of work per document so concurrent requests can overlap. The trial uses HTTP/1.1 on IPv4 loopback, then HTTPS with a temporary CA and verified server certificate. Both builds use the same HTTPS helper. The first round starts with the old binary and subsequent rounds alternate the order.

The test verifies each heading and URL in discovery order, successful field checks, byte-identical JSON Lines across builds and rounds per origin, exactly one request for each page plus robots, and a per-origin request peak within the job limit. The server counts distinct client sockets by remote address and port. Throughput includes startup and shutdown. The `summary` gives per-metric medians alongside the raw `trials`. The report includes versions and executable hashes. Output hashes include the ephemeral port, so they are comparable within one invocation.

Linux memory sampling reads the Spider process's `VmHWM` and sums resident memory for Spider and its HTTPS helper at roughly 5 ms intervals. `combined_rss_kib` is the largest sampled sum. It can double-count shared libraries and miss short peaks. Unavailable measurements are null. The fixture server runs separately. Shared host load and TLS setup affect the results. The benchmark has no timing thresholds.

The separate `recovery` checks use 33 documents and one job. The fixture withholds the response to document 17 while the driver kills the test crawl. Resume must replay the first 16 committed rows, check robots and fetch only the remaining 17 pages. A second resume must return the full output byte for byte without making a request. These checks run for both transports and both builds.
