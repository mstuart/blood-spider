# Distribute crawls across workers

Use `python3 -m pipeline` to split a crawl across processes or hosts. SQLite stores the queue, leases, and committed results on one machine. Each worker slot runs [a native Spider job](jobs.md) for one seed at a time. Add `--persistent` to reuse a Spider process across seeds. The scheduler requires Python 3.11 or later with SQLite and uses only the standard library.

## Run the example locally

1. Build `./spider` and start the example site from the repository root.

   ```sh
   python3 -m http.server 8765 --bind 127.0.0.1 --directory examples
   ```

2. In another terminal, create a queue from the [example plan](../examples/pipeline.json) and start the workers. Use a fresh database path for each plan. Keep the database and its WAL files in a private local directory.

   ```sh
   umask 077
   python3 -m pipeline init crawl.db examples/pipeline.json
   python3 -m pipeline work crawl.db --workers 4 --spider ./spider --persistent
   python3 -m pipeline status crawl.db
   python3 -m pipeline export crawl.db --output products.jsonl
   ```

3. Check that `status` reports 2 completed seeds (`done`), 1 record, 1 duplicate, and 0 conflicts. Both pages contain the same SKU and values. The export uses the higher-priority seed's URL and the second stage lowercases the title.

   ```json
   {"key":"FN-01","source":"http://127.0.0.1:8765/original.html","data":{"price":29.0,"sku":"FN-01","title":"field notes"}}
   ```

Run additional `work` processes on the same host against the same file. Each process runs up to `--workers` asynchronous tasks (1–32, default 4). Each task awaits the next row and its middleware before reading more output. By default, workers exit once the queue has no pending or active seeds.

## Reuse native processes

With `--persistent`, each slot starts `spider worker` on its first lease and sends one request at a time over standard input. The process can reuse HTTP connections. Each seed gets fresh robots rules, link history, crawl limits, and verification counters. The worker sends inline settings and creates no temporary job files. Use a matching Spider binary and Python package on each host.

Omit `--persistent` to launch `spider run` with a private temporary plan for each lease. Both modes use the same queue, middleware, and result limits. You can mix them in one run.

## Add seeds while workers run

Use `--idle-timeout` to keep slots available after a queue drains. For example, start workers with a 60-second idle period.

```sh
python3 -m pipeline work crawl.db --persistent --idle-timeout 60
```

In another terminal on the database host, add a JSON array of seeds. With the example server running, a query string gives the same product page a new queue URL.

```sh
printf '%s\n' '[{"url":"http://127.0.0.1:8765/original.html?batch=2","priority":5}]' > more.json
python3 -m pipeline enqueue crawl.db more.json
python3 -m pipeline status crawl.db
```

After the new seed finishes, the example has three completed seeds, one record, and two duplicates. `enqueue` validates the entire file before adding seeds in one transaction. The same settings and middleware apply to new seeds. A duplicate URL can raise the priority of a queued seed. It leaves leased, completed, and failed seeds unchanged. Each file can contain up to 8 MiB, and the database can hold 100,000 distinct seeds across all states.

The idle timeout accepts 0–86400 seconds and defaults to 0. It applies to local and remote workers. If workers have already exited, run `work` again to pick up the new seeds.

## Configure a queue

Use trusted plans for sites you have permission to crawl. Workers can reach local services. The UTF-8 JSON plan can contain up to 8 MiB, with up to 120 KiB of settings excluding seeds. Spider validates the extraction schema and link selector when it starts each seed.

| Field           | Behavior                                                                                                                                                                                                                              |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `schema`        | Required [extraction schema](../examples/product.json) shared by every seed. Set `key` to a required field that identifies a record across all sites.                                                                                 |
| `seeds`         | Supply 1–100,000 objects with an HTTP(S) `url` and optional integer `priority` (0–2147483647, default 0). Use ASCII hostnames without credentials. Higher priorities run first among eligible seeds. Ties follow input order.         |
| `crawl`         | Shared [job settings](jobs.md#configure-a-job) for `depth`, `limit`, `follow`, `delay_ms`, `timeout_ms`, `retries`, and `auto_throttle`. Each seed runs with `jobs` of 1 and its own robots policy. Cookie sessions aren't supported. |
| `per_origin`    | Concurrent live leases for one scheme, host, and port across all workers. Defaults to 1, up to 16. Leave it at 1 for sites with crawl delays. Separate crawls don't share delay timers.                                               |
| `max_attempts`  | Total leases per seed, including the first. Defaults to 3, from 1 to 10.                                                                                                                                                              |
| `lease_seconds` | Time a worker can go without renewing its lease. Defaults to 30, from 3 to 3600 seconds.                                                                                                                                              |
| `stages`        | Up to 32 ordered row filters and transformations. Defaults to an empty list.                                                                                                                                                          |

The queue ignores URL fragments, folds host case, removes default ports, and treats an empty path as `/`. Duplicate seeds keep the highest priority. Each seed has an independent link history, so overlapping crawls can fetch the same page. Spider follows same-origin links and enforces robots rules inside each crawl.

## Process verified records

Use `{"op":"keep","field":"title","equals":"Field Notes"}` to keep a matching value of the same JSON type. Use `lower`, `upper`, or `strip` with a string field and omit `equals` to transform text. Transformations skip null values. The original record key controls deduplication even when middleware changes the data.

For custom processing, save this trusted Python file as `tag.py`. Each `process` coroutine receives a data dictionary, the page URL, and the original key. Return a JSON-compatible dictionary to continue or `None` to drop the row.

```python
async def process(data, source, key):
    if data["price"] <= 0:
        return None
    return {**data, "tag": "product"}
```

Pass the same files in the same order to every worker. The queue checks a digest of their contents before issuing leases. Only load code you trust. Modules execute with the worker's permissions.

```sh
python3 -m pipeline init tagged.db examples/pipeline.json --middleware tag.py
python3 -m pipeline work tagged.db --middleware tag.py
python3 -m pipeline export tagged.db
```

Repeat `--middleware FILE` to chain modules after the built-in stages. Calls run in order per row and can overlap across seeds. Use nonblocking I/O so other tasks can renew leases. Keep external writes idempotent because a retry can run the same middleware again.

### Preserve exact prices

Use a text field if you need every digit or the original number of decimal places. For the [example plan](../examples/pipeline.json), replace the price field with this definition.

```json
{ "name": "price", "css": "[itemprop=price]", "type": "text" }
```

With this field, `149109234501231.01` and `149109234501231.00` stay distinct. If both prices appear for the same key, `conflicts` shows both strings. Update any numeric filters or middleware to handle strings.

With `type: "number"`, the pipeline accepts a decimal only if writing the parsed Python float back to JSON preserves its decimal value. For example, `29.00` can become `29.0`. Integer tokens such as `9007199254740993` stay integers. If rounding would change a value, the worker fails the seed without retrying or committing any of its rows. Check `status` for the precision error.

The same check applies when reading plans and stored JSON for export. Older queues may already contain rounded values or count different prices as duplicates. The database cannot recover lost digits. Recrawl into a new queue with a text field to verify those records.

## Review conflicting records

If two pages give different prices for the same key, both seeds can finish successfully. The queue retains both observations and excludes that key from `export`. Check the counts and write the disputed rows to a separate file on the database host.

```sh
python3 -m pipeline status crawl.db
python3 -m pipeline conflicts crawl.db --output conflicts.jsonl
```

For example, if the second page in the local example lists a price of 39.00, `status` reports 2 completed seeds, 0 records, 0 duplicates, and 1 conflict. The review file contains two lines.

```jsonl
{"key":"FN-01","source":"http://127.0.0.1:8765/original.html","data":{"price":29.0,"sku":"FN-01","title":"field notes"},"occurrences":1}
{"key":"FN-01","source":"http://127.0.0.1:8765/moved.html","data":{"price":39.0,"sku":"FN-01","title":"field notes"},"occurrences":1}
```

The queue compares `data` after stages and middleware, grouped by the original key. It sorts object fields recursively before comparing the JSON. Array order and value types matter. For example, `true`, `1`, and `1.0` are distinct after Python decodes the row. The source URL doesn't affect equality.

| Count        | Meaning                                                                                                                                                         |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `records`    | Keys with one distinct value. Each appears once in `export`. The source comes from the highest-priority seed. Ties use the lexicographically smallest page URL. |
| `duplicates` | Additional observations of the same key and value, including repeats of a disputed value.                                                                       |
| `conflicts`  | Keys with at least two distinct values. A third value for the same key leaves this count unchanged.                                                             |

`conflicts` writes one line per distinct key, value, and source, sorted by key, serialized data, and URL. `occurrences` counts observations of that combination. Keep this file private because it contains full URLs and field values. Compare the source pages and check that your key identifies the same item across sites. To apply a corrected plan or middleware, start a new queue. Adding more matching rows can't clear an existing disagreement.

### Check exit codes

| Command     | Exit 0                                           | Exit 1                                                          |
| ----------- | ------------------------------------------------ | --------------------------------------------------------------- |
| `work`      | The queue drained without failures or conflicts. | A seed failed or a key has conflicting values.                  |
| `export`    | Wrote committed records in key order.            | Wrote the undisputed records and omitted every conflicting key. |
| `conflicts` | The review file is empty.                        | Wrote observations for all conflicting keys.                    |

These commands exit 2 for setup or operational errors. `status` exits 0 when it can read the counts, even if seeds failed or values conflict. Each export represents one committed snapshot. A later batch can make a previously exported key disputed. Before publishing a final export, stop adding seeds and check that `queued`, `leased`, `failed`, and `conflicts` are all zero.

### Replace an export file safely

Use `--output FILE` with `export` or `conflicts` when other processes read the file. Choose a dedicated file in a private local directory. The command writes a temporary file in that directory, syncs it, and atomically replaces the destination. Exit codes 0 and 1 both publish a complete snapshot, even if it contains zero rows. Each command takes its own snapshot.

If a row fails validation or the disk fills before replacement, the previous file stays intact. A process killed before replacement can leave a private `.pipeline-*` file. Rerun the command to publish a fresh snapshot. On POSIX, a directory sync failure after replacement can return exit 2 with the new file already visible.

Omit `--output` to stream JSON Lines to stdout. Shell redirection with `>` truncates an existing file before the command starts. Discard partial stdout on exit 2.

## Upgrade an existing queue

Before opening an older queue with the 0.9 pipeline, stop all workers and the coordinator. Back up the database with SQLite's backup API and upgrade the pipeline on every host. The first command that opens the database, including `status`, upgrades it in one transaction. The upgrade preserves seeds, leases, settings, and surviving rows. It rolls back if a stored row is invalid. To return to an older release, restore the backup.

Older versions kept only the first row for each key. If those versions discarded rows, `status` reports their count as `legacy_duplicates` separately from verified duplicates. The database can't recover their sources or values, so zero known conflicts doesn't establish that the original pages agreed. Recrawl into a new queue if you need that assurance. When a new observation matches a surviving row, its source takes precedence because the older database didn't store the originating seed's priority.

## Connect another host

Keep SQLite on the coordinator's local disk. Sharing the file over NFS can break locking. The coordinator listens only on IPv4 loopback. Give the same secret to trusted workers through a secret manager. Set `SPIDER_PIPELINE_TOKEN` to a random token of 32–256 visible ASCII characters on both machines. Anyone with the token can claim seeds and submit results.

On the coordinator, initialize a new queue with URLs reachable from every worker and start the server.

```sh
python3 -m pipeline serve crawl.db --port 9786
```

On the worker, replace `user@queue.example` with your SSH destination and keep the tunnel open. Each worker needs a local copy of Spider, the pipeline package, and any middleware files. Loopback URLs in a plan refer to the worker's own machine.

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:9786:127.0.0.1:9786 user@queue.example
```

In another terminal on the worker, run the following command with the token set.

```sh
python3 -m pipeline work --coordinator http://127.0.0.1:9786 --workers 4 --persistent
```

Run `status`, `export`, and `conflicts` on the coordinator. Use matching coordinator and worker versions. Opening an older queue adds receipt tables for new remote claims, completions, and failure reports.

If a connection breaks or a reply ends early, the worker retries a claim, completion, or failure report once. SQLite saves a receipt in the same transaction as the queue update, so the coordinator can recognize the retry after a restart.

- For a claim, the worker repeats the same request ID. If the coordinator already issued a lease, it returns that lease only while it's active. This doesn't extend the deadline or use another attempt. If the lease has ended, the worker polls again with a fresh ID.
- For a completion, the worker resends the same batch. The coordinator can confirm a committed result even after lease expiry. A changed batch or another lease can't replace the result.
- For a failure, the worker resends the same error and retry decision for that lease. If the coordinator already recorded the failure, it confirms the report without restarting the retry delay or changing a later attempt. Each accepted failure report adds one receipt with a 32-byte digest, the seed ID, and the attempt number. SQLite keeps at most `max_attempts` failure receipts per seed.

If a renewal reply breaks or ends early, the worker retries once with the same seed and token while the original lease budget permits. A second accepted renewal can extend the active lease again. It uses no additional attempt and writes no receipt. The worker still schedules the next renewal from the first send time. If the coordinator rejects the token or the deadline passes, the worker discards that attempt’s rows.

If both replies fail, restore the tunnel and restart the worker against the same queue. A restarted worker makes fresh claims. If the worker missed both replies to a successful claim, the lease stays active until it expires and counts toward `max_attempts`. Committed seeds stay complete. A new attempt on an uncommitted seed can repeat external middleware effects, so use an idempotent write or deduplicate by key.

## Recover an interrupted run

On POSIX systems, send `SIGTERM` to the `python3 -m pipeline work` process and wait for it to exit. It stops its native Spider processes and exits with code 143. This works with local and remote queues, with or without `--persistent`. A blocking middleware hook or a pending coordinator call can delay shutdown. A forced stop with `SIGKILL` skips cleanup and can leave a child fetching pages.

Stopping a worker leaves unfinished leases in place until they expire. Each one counts toward `max_attempts`. Requests already sent can still reach the site, and the coordinator can commit a batch it already received. Check `status` on the coordinator before resuming.

Run `work` again against the same database. Workers renew leases every third of the lease period. The next claim or status check requeues an expired lease unless the seed exhausted its attempts. The replacement worker starts that seed from the beginning. A late result from the previous worker can't overwrite a committed batch.

Workers measure each lease on a monotonic clock from the start of the claim or last successful renewal request. Time spent waiting for the reply counts against the lease. A worker reserves the final quarter-second for cleanup. If a claim arrives too late, the worker skips it. If renewal stalls past that cutoff, the worker stops its child and discards the uncommitted rows even when `--timeout` would allow a longer crawl. A pending network or SQLite call can still finish in the background. Choose a longer lease if the coordinator regularly takes several seconds to reply.

A worker retries a transport failure, an expired attempt deadline, a terminated native process or malformed worker output with exponential delays starting at 1 second and capped at 60 seconds. A persistent slot discards its process after a timeout, lost lease, interrupted stream, or invalid response. Its next lease starts a new process. The native crawler handles HTTP retries within a seed. Set `--timeout` on `work` to limit each whole attempt to 1–86400 seconds (default 600). Robots denials, failed verification, no native matches, or middleware exceptions fail the seed. A successful native crawl whose rows all pass through a dropping filter completes with zero records.

If a middleware function raises an exception, the worker reports `middleware failed` and stops retrying that seed. This includes `TimeoutError`, `BrokenPipeError` and `ConnectionResetError` raised by the function itself. If the worker’s own deadline expires while the function is running, the entire attempt can still repeat.

A failed attempt leaves no partial rows in SQLite, but it can’t undo a write to another service. Make external writes idempotent, for example by using the record key as an idempotency key. If possible, write to other systems from the committed export instead.

Each attempt can process up to 10,000 rows, with a 1 MiB limit per native JSON line and an 8 MiB result budget including envelope space. Lower `crawl.limit` or split large seeds to stay within those bounds. SQLite commits observations, counts, and seed completion together. An invalid batch leaves all three unchanged.

If `work` exits 1, check `status` for the first 20 failures by seed ID and the number of [conflicting keys](#review-conflicting-records). Correct the plan or middleware and use a new database to rerun failed seeds. `export` can still write undisputed records from completed seeds while other seeds are in progress or have failed.

## Read the worker protocol

The pipeline handles this protocol for you. To write your own local supervisor, send `spider worker` one UTF-8 JSON object per line on stdin. Use a fresh positive 64-bit unsigned `id` for every attempt. Each request accepts a single `seed` containing a URL, a keyed inline schema, and optional fields from `crawl`. The worker fixes `jobs` at 1 and rejects session, file, and helper settings. Only send trusted URLs, since the process can contact local services.

For example, with the example server running, send this line to `./spider worker`.

```json
{
  "id": 1,
  "seed": {
    "url": "http://127.0.0.1:8765/original.html",
    "depth": 0,
    "schema": {
      "rows": "article",
      "key": "sku",
      "fields": [{ "name": "sku", "css": ":scope", "attr": "data-sku" }]
    }
  }
}
```

Read stdout until the matching summary arrives before sending another request. Each provisional line contains `id` and a [job row](jobs.md#process-the-stream) in `row`. The last line contains `id`, `summary`, and `error`. A successful response to the example ends with this line.

```json
{
  "id": 1,
  "summary": {
    "seeds": 1,
    "pages": 1,
    "emitted": 1,
    "rejected": 0,
    "filtered": 0,
    "duplicates": 0
  },
  "error": ""
}
```

Commit only when `error` is empty, one seed finished, no rows were rejected, and the positive `emitted` count matches the verified rows received before middleware. Discard the entire batch on a mismatched ID, missing summary, or error. A well-formed request can return an error and leave the process ready for another seed. An invalid envelope, duplicate JSON member, non-UTF-8 input, unfinished line at EOF, or request over 128 KiB excluding the newline stops the process with exit 2. Close stdin between requests to shut it down with exit 0.
