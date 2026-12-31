# Run a persistent crawl

Use `spider frontier` when several seeds overlap or you need to continue a large crawl after a restart. The native Blood queue uses SQLite on local disk. It stores URLs, scheduling state and selected values. To save entire pages for later extraction, use a [crawl journal](journal.md) instead.

## Try a crawl

Create a fresh directory for each collection. These commands assume a local HTTP fixture at `127.0.0.1:8765`. From the repository root, run `python3 -m http.server 8765 --bind 127.0.0.1 --directory examples` in another terminal. The example reads the same page twice with different fragments. Spider schedules one visit.

```sh
printf '%s\n' 'http://127.0.0.1:8765/original.html' 'http://127.0.0.1:8765/original.html#again' |
  ./spider frontier enqueue sample-queue
./spider frontier status sample-queue
./spider frontier work sample-queue --css h1 --jobs 4 --limit 100
./spider frontier export sample-queue
```

Check `values` for `["Field Notes"]`. The `submitted` count includes duplicates. `pending` counts distinct unfinished URLs and includes `leased`. Run `status` again after an interrupted worker to see how much work remains. `export` streams a snapshot as JSON Lines in discovery order. Each row includes the task ID, requested URL, any redirect target, HTTP status when available, error and selected strings. Check `error` before using `values`. A successful empty list means the selector found no values.

## Control the workload

- Pipe one absolute HTTP or HTTPS URL per line into `enqueue`. Use `--depth N` from 0 to 32 to follow same-origin links. The default of zero visits only the seeds. The first submission of a canonical URL determines the remaining depth. Repeating a URL never resets its result.
- Use `work --limit N` to bound this invocation. The default is 1,000 visits. Run another worker with the same selector to continue. Limit is a worker budget, independent of the number of URLs on disk.
- Use `--jobs N` from 1 to 16 to cap a batch on a single origin. The default is four. Separate worker processes can lease other origins. A positive robots crawl delay forces sequential requests. Use `--delay-ms`, `--timeout-ms` and `--retries` to set request limits. Defaults are 250 ms, 15 seconds and two retries.
- Pass `--https-pool ./spider-pool` to reuse [TLS connections and HTTP/2 streams](https.md) within a batch. The remote worker chooses the executable locally.
- Use `--adaptive` to start at one request per origin, increase by one after a fast batch and halve after failures, long responses or a robots delay. Use [resource monitoring](operations.md) and `--pressure FILE` to cap the batch at half the specified jobs from 75% pressure and one at 90%. The file must contain an integer percentage. Keep the monitor running.
- Select values with `--css SELECTOR`. The default selector is `title`. Keep the selector consistent across processes. Results do not include page bodies. Use the [bindings](integrations.md) for direct extraction on saved HTML.

By default, Spider reads `robots.txt` before every batch. To reduce repeat requests in a local `work` process, choose a short lifetime in milliseconds.

```sh
./spider frontier work sample-queue --css h1 --jobs 4 --robots-ttl-ms 30000
```

This command reuses a parsed policy for up to 30 seconds. A site can change its rules during that interval. Leave the option at zero when you need a fresh check for each batch. The maximum is 3,600,000 ms. Each worker keeps up to eight origins in memory and only reuses successful 2xx responses. Missing files, errors and expired policies trigger another lookup on the next batch. Restarting a worker clears its cache. Remote `execute` always checks the policy.

A local worker can visit another ready origin while the first waits for its crawl delay. If every available origin has a future deadline, `work` waits until the earliest one without holding the database lock. It exits if all remaining tasks belong to active leases. A separate `claim` always returns immediately when no work is ready.

A page with 1,000 or more distinct outgoing links at a depth that requires discovery fails the visit to avoid silently publishing a partial list. A result row can use at most 1 MiB without links or 2 MiB with links. Enqueue commits up to 8,192 URLs or about 4 MiB per transaction. If a later batch fails, correct the input and resubmit it. Earlier commits remain in place.

## Upgrade a queue from 0.12

Stop all workers, then back up the closed queue directory. Upgrade the coordinator and workers together. The first `enqueue`, `claim` or completed write builds counters from existing tasks in one transaction. Allow time for a scan on a large queue. Subsequent writes update the counters as they commit. You can read or export an older queue before migration. To roll back, restore the backup before starting older writers. They do not maintain the counters.

## Interpret an export

`status` counts uncompleted tasks in `pending`. The `leased` count is part of that number. A queue has finished when `pending` reaches zero. New seeds and discovered links can increase it again.

`export` reads one consistent snapshot. Rows follow insertion order, which can vary with concurrent imports. A successful page has its requested `url`, `id`, HTTP `status` and the selected `values`. An empty array can mean a successful response with no matches. Check `error` before using a row.

A permitted redirect stores its destination in `redirect` and counts as a successful request. Spider queues that destination at the same depth, once per canonical URL, and checks robots again before fetching it. A redirect to an existing task reuses that task. A chain can add up to five hops. A blocked destination or partial HTTP response fails only its own row.

Workers serialize short database operations and wait up to 15 seconds for a busy coordinator. A lease starts after the worker acquires the lock. A worker checks the remaining lease before waiting for a retry or a scheduled request. An interrupted batch can leave an active lease until it expires.

## Distribute work

Keep the database on the coordinator. Use trusted workers, synchronized clocks and an authenticated channel such as SSH. The worker fetches the URLs specified by its input. Use network isolation appropriate to the sites you allow. Do not accept claims or replies from untrusted sources.

```sh
set -euo pipefail
claim=$(./spider frontier claim sample-queue --jobs 4 --lease-ms 600000)
if [ "$claim" != null ]; then
  printf '%s\n' "$claim" |
    ssh worker.example.org 'spider frontier execute - --css h1' |
    ./spider frontier complete sample-queue
fi
```

Replace the SSH host and directory before use. A claim of `null` means there is no work available right now. Other workers may still hold leases. Each lease covers one origin and defaults to ten minutes. Choose a lease long enough for the slowest permitted batch, including delays and retries. A worker that loses its lease can still have performed network requests. Delivery is at least once. A stale or repeated completion cannot overwrite the accepted result.

Spider checks task identities, URL scope, remaining depth and ticket before committing an entire reply and newly discovered links in one transaction. No write transaction stays open during HTTP requests. When a worker dies, the next worker can take its tasks after expiration. A completed task with a recorded error stays in the export for review. A `work` exit code of 1 indicates completed failures, and 2 means an input, storage or worker protocol problem.

Use a private, trusted directory with mode `0700` on POSIX. The queue contains URLs and extracted data, which can be sensitive. Never open a queue supplied by another party or share the database over a network filesystem. Back up the entire directory after all workers stop. Each queue must use a single coordinator host and one Spider version.
