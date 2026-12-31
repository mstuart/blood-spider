# Monitor a crawl and process its results

The optional `spider_ops` CLI samples a [persistent frontier](frontier.md). The live dashboard, JSON status and metrics expose queue counts and host resource use. They omit URLs, page contents, error messages and directory names. A separate export command reads full results.

Run the examples from a source checkout on Linux with Python 3.11 or newer and a built `./spider`. The examples assume an initialized `sample-queue` from the [frontier walkthrough](frontier.md#try-a-crawl). Pass `--spider PATH` on any command to select another trusted build. Only OpenTelemetry export and the integration tests need extra packages.

## Open a local dashboard

```sh
python3 -m spider_ops serve sample-queue --port 9324 --interval 5
```

Open the printed address, normally `http://127.0.0.1:9324/`. The dashboard shows completed pages, waiting and leased work, successes, failures, CPU and memory use. The chart keeps up to 60 pressure samples in the browser. New links can increase the total and reduce the completion percentage. Reloading clears the chart.

The server binds only to IPv4 loopback. Use `--port 0` to request a free port. The literal address and port must match the Host header. The server rejects cross-origin browser requests and provides no queue controls. Any local process can still read aggregate metrics. Keep this service on a trusted machine and avoid exposing it through a proxy or port forward.

The dashboard reads a cached sample. Refreshing the page does not start another database query. The default poll interval is five seconds, adjustable from 1 to 3,600 seconds. On a large queue, allow extra time between status queries and watch the sample timestamp. A status call taking more than five seconds stops monitoring.

## Use CPU and RAM to limit concurrency

Use one monitor per pressure file. To write samples as JSON Lines, run this command in a terminal.

```sh
python3 -m spider_ops monitor sample-queue --pressure sample-queue/pressure
```

Wait for the first line, then start the worker in a second terminal. This example uses the selector from the frontier walkthrough.

```sh
./spider frontier work sample-queue --jobs 4 --adaptive \
  --pressure sample-queue/pressure --limit 1000 --css h1
```

You can also pass `--pressure sample-queue/pressure` to `serve` to maintain the file alongside the dashboard. Use `monitor --once` to print one sample and exit. For continuous adaptation, keep the sampling process running. If it stops, the worker can continue using the last sample indefinitely.

CPU use is the share of measured CPU ticks spent outside idle and I/O wait in Linux `/proc/stat`. The initial sample spans at least 250 ms. Memory use comes from `MemTotal` and `MemAvailable` in `/proc/meminfo`. Measurements reflect the host exposed by procfs and may differ from container quotas. Pressure is the higher rounded percentage. At 75% the native worker halves the batch ceiling, with a minimum of one. At 90% the ceiling becomes one. Origin-specific scheduling and robots delays can reduce concurrency further.

Select a dedicated path in a private directory. Each update atomically replaces the file with a private file containing an integer from 0 through 100. The monitor rejects symlinks, shared or nonnumeric files, and names beginning with `frontier.db`. Queue status always comes from `spider frontier status`.

## Collect metrics

While `serve` is running, inspect the same snapshot as JSON or Prometheus text.

```sh
curl --fail http://127.0.0.1:9324/status
curl --fail http://127.0.0.1:9324/metrics
```

The JSON includes a Unix timestamp in seconds. Metrics use the `blood_spider_` prefix and have no per-URL labels. All seven instruments are gauges.

| Name               | Meaning                                                              |
| ------------------ | -------------------------------------------------------------------- |
| `pending`          | Unfinished pages, including leased pages                             |
| `leased`           | Pages with current leases. Waiting pages equal pending minus leased. |
| `succeeded`        | Completed pages without a recorded error                             |
| `failed`           | Completed pages with a recorded error                                |
| `cpu_percent`      | Busy CPU during the sample                                           |
| `memory_percent`   | RAM unavailable for new work                                         |
| `pressure_percent` | Percentage supplied to the adaptive worker when enabled              |

To push these gauges to an OpenTelemetry Collector, install the pinned Python SDK and OTLP/HTTP exporter. Start the collector separately with a local HTTP metrics receiver.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install --only-binary=:all: -r spider_ops/requirements.txt
python3 -m spider_ops monitor sample-queue --once \
  --otlp http://127.0.0.1:4318/v1/metrics
```

The optional `--otlp` flag also works with `serve`. It requires the exact HTTP loopback address, an explicit port and the `/v1/metrics` path. The exporter uses protobuf and sets the service name to `blood-spider`. It disables environment proxies and redirects. An export error stops monitoring. To run the local regression checks, including a temporary collector and a native queue, use `python3 scripts/ops.py ./spider`.

## Filter exports with local plugins

`python3 -m spider_ops export sample-queue` writes complete native records in discovery order, including failures. URLs and data can contain secrets. To emit only titles and task IDs, save this file as `titles.py` in a trusted directory.

```python
async def process(data, source, key):
    if data["error"] or not data["values"]:
        return None
    return {"id": key, "title": data["values"][0]}
```

```sh
python3 -m spider_ops export sample-queue --plugin ./titles.py
```

Each `--plugin PATH` adds a [pipeline middleware](pipeline.md) function. Functions run in command-line order, one page at a time. The first receives the native page record as `data`. Later functions receive the previous result. All receive the original URL as `source` and the decimal task ID as `key`. Return a dictionary to continue or `None` to skip the record. JSON Lines go to stdout. Keep plugin logs off stdout.

Plugins execute with your full Python permissions. Only load reviewed local files. Plugins never run in the dashboard. The exporter checks record framing and increasing task IDs and limits each input and final output record to 1 MiB. A plugin can still use unbounded resources. A slow plugin can keep a queue read transaction open, increasing SQLite journal use.

Exit code 2 indicates a failed operation. Earlier lines might already have been written. Check the exit status before importing a file. A repeated export starts a new snapshot and can repeat earlier records.
