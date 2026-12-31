# Choose how to send Markdown pages from Python

Send one batch if all pages are ready. If pages arrive in small groups, [keep a Markdown session open](../../bindings/python/README.md#reuse-a-markdown-worker). A session avoids starting the CLI for every group.

## Compare 64 small saved pages

The [measurements](results.json) cover 12 rounds on Linux x86-64 with Python 3.12.14 and an optimized Spider 0.37.0 build. Each entry shows the median wall time for all 64 pages. Every method returned the same expected strings, including empty results.

| Method | CLI starts | Median per 64 pages | Rounds where the session was faster |
| --- | ---: | ---: | ---: |
| One call per page | 64 | 165.17 ms | 12 of 12 |
| One batch | 1 | 7.30 ms | 3 of 12 |
| Eight batches of eight with fresh workers | 8 | 27.13 ms | 12 of 12 |
| Eight batches of eight in one session | 1 | 10.03 ms | — |

The median paired time ratio for a session compared with eight fresh workers was 0.268. This ratio compares the two times in each round before taking the median. When all 64 pages were ready, one batch usually finished sooner.

The [runner](run.py) rotates the execution order and includes startup, Markdown conversion, decoding and worker shutdown. It checks results outside the timer against strings supplied independently of the executable. Repeated synthetic pages exercise Unicode, links, code, tables and empty output. There are no network requests, browser launches or delays between groups. A separate offline data selection was active on the shared host. Startup costs may matter less for large pages.

## Check or rerun

Run from the repository root. The first two commands need only Python. The third needs the compiled CLI and uses the checked-out Python client.

```sh
r=benchmarks/markdown_sessions
python3 -I -B "$r/test.py"
python3 -I -B "$r/run.py" --verify "$r/results.json"
python3 -I -B "$r/run.py" --spider ./spider > /tmp/markdown-sessions.json
python3 -I -B "$r/run.py" --verify /tmp/markdown-sessions.json
```

Add `--smoke` to both the run and verification commands for a smaller functional check. Do not compare its timings with the full workload.
