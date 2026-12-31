# Compare repeated extraction calls in Python

How much time does a session save when the schema and labels stay the same? We sent 32 saved HTML pages through the Python 0.21 client in each round. The session beat the one-shot client in **35 of 36 rounds**. A custom lxml reader beat the session in 30.

| Reader | Median per 32 pages | Correct | Wrong | Withheld |
| --- | ---: | ---: | ---: | ---: |
| Two one-shot `extract_many` calls | 14.33 ms | 222 | 0 | 72 |
| Two open extraction sessions | 4.21 ms | 222 | 0 | 72 |
| Custom in-process lxml reader | 3.65 ms | 222 | 0 | 72 |

All three readers withheld exactly the 72 prices that lacked a reliable association. The [fixtures](../checked/) include tables with grouped headings and offers with accessible labels. The lxml code knows the target labels and layouts. It does less work than the Spider clients, which also check typed rows and field statuses and communicate with a separate process. This test measures a specific application on saved HTML. It does not measure transport, page rendering or general extraction accuracy.

## What the timer covers

Each fixture family has a different baseline. Both Spider paths use a recovery threshold of 75. One-shot calls start a fresh worker per family and wait for it to exit. The session path keeps one worker per family across requests. [Use the session API](../../docs/integrations.md#reuse-a-worker-across-batches) when several requests can share one rule.

The [runner](run.py) sets up the pages and records the baselines before timing. It runs three blocks with a new pair of sessions in each. Each block starts with an untimed warm-up for every reader. The next 12 rounds cover all six orders twice. The timer includes the Python call and result decoding. Session setup and shutdown, fixture generation and answer checking are outside it. After each call, the runner checks all prices against the saved answers and every Spider field status against the reference recovery output. It checks the cumulative exit status when closing each session.

The [36 rounds](results.json) ran on shared Linux x86-64 with a four-CPU quota on an AMD EPYC 9V74. We paused other project benchmarks and builds for this run. The software was CPython 3.12.14, lxml 6.1.1, libxml2 2.14.6 and a local Spider 0.21.0 release build. The median paired session time was 32% of the fresh time and 120% of the lxml time. Ratios use paired observations, so they can differ from dividing the medians.

In an [earlier run during other builds](loaded.json), the same client and executable took 20.33 ms fresh and 7.32 ms in sessions. The custom reader took 4.90 ms. Both runs recorded zero CPU quota throttles, which cannot rule out contention. Compare measurements from within a run.

## Reproduce the comparison

From the 0.21.0 checkout, build the native CLI in release mode. Use Python 3.12 in a virtual environment.

```sh
python3 -m pip install lxml==6.1.1
python3 -I -B benchmarks/sessions/run.py --spider ./spider > /tmp/spider-sessions.json
python3 -I -B benchmarks/sessions/run.py --verify /tmp/spider-sessions.json
```

To check the archived timings, response digests, method order and summaries without installing lxml or launching Spider, run these commands.

```sh
python3 -I -B benchmarks/sessions/run.py --verify
python3 -I -B benchmarks/sessions/run.py --verify benchmarks/sessions/loaded.json
```
