# Compare Spider with an asynchronous Python crawler

This driver reuses the [sustained network fixture](network.md). Each engine gets the same page bodies, document count, robots file, per-origin concurrency cap, service delay and temporary certificate authority. The fixture listens only on IPv4 loopback. HTTPS uses verified certificates and HTTP/1.1. Both Spider versions use the same local HTTPS helper.

Run on Linux from the repository root with Python 3.11 or later, OpenSSL, a built `./spider`, and the [HTTPS helper](../../docs/https.md). Supply a trusted older executable. The following package versions match the measured Python client.

```sh
python3 -m venv /tmp/spider-peer
/tmp/spider-peer/bin/python -m pip install aiohttp==3.14.5 lxml==6.1.1
/tmp/spider-peer/bin/python benchmarks/field/peer.py \
  --old /path/to/spider-0.11.0 --current ./spider --pool ./spider-pool \
  --jobs 4 --pages 1000 --rounds 3 > /tmp/peer.json
```

Each round runs three fresh client processes in rotation. The default three rounds put each engine first, second and third once per transport. Every client must fetch robots first, discover the child links from the seed, skip the disallowed URL, deduplicate the fragment variant and extract exactly one correct heading per page. Tests reject unexpected requests, missing or repeated values, failed field checks and concurrency above the configured limit.

The Python client uses `urllib.robotparser`, a pooled aiohttp session and lxml's HTML parser. Available workers claim the next URL immediately. They flush JSON Lines in completion order. Spider checks and emits rows in discovery order with additional validation metadata. The verifier compares every URL and value after sorting and checks Spider's raw output for byte equality across both versions and rounds. The ephemeral port is part of the output, so hashes can change between invocations.

## Interpret the results

- `pages_per_second` includes program and interpreter startup, imports, connection setup, parsing, output and shutdown. The fixture and certificate setup happen outside this interval.
- `arrival_intervals_per_second` measures the number of request intervals divided by elapsed time from the first robots request to the last document request arriving at the server. This removes launch and first-connection overhead. It also excludes the last responses and client shutdown. Use this as a separate view of request scheduling.
- `requests`, `connections` and `peak_origin_requests` come from the fixture. The `summary` reports medians of the raw `trials`. Timing is descriptive and never determines success.
- Linux `main_hwm_kib` tracks the client process's high-water mark. `combined_rss_kib` is the largest sampled resident sum including the Spider HTTPS helper. Sampling at roughly 5 ms intervals can miss short peaks and double-count shared pages.

This Python crawler is specific to the controlled depth-one site. Its smaller output and continuously scheduled workers differ from Spider's field reports and batching. The 2 ms document delay and local server can dominate throughput. These runs do not measure full framework behavior, long-distance networking or application-specific extraction quality. Use [the separate interruption benchmark](network.md) for journal recovery.
