# Run a persistent crawl

Use `spider frontier` when several seeds overlap or you need to continue a large crawl after a restart. The native Blood queue uses SQLite on local disk. It stores URLs, scheduling state and selected values. To save entire pages for later extraction, use a [crawl journal](journal.md) instead.

During local work Spider keeps the SQLite writer open between leases. It commits each claim before fetching and commits results before taking the next lease. On [1,024 local HTTPS pages](https://github.com/mstuart/blood-spider/blob/main/benchmarks/frontier_store/README.md), this reduced median wall time at four jobs from 2.21 seconds to 0.92 seconds. Peak resident memory rose by about 0.6 MiB. Measure on your own disk before choosing a job count.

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
- Pass `--https-pool ./spider-pool` to [reuse HTTPS connections](https.md) when the server allows it. Local `work` keeps one helper across consecutive batches for the same origin. It closes the helper when it switches origins, records a failed visit, or exits. Remote `execute` uses its own helper for one claim. Choose the executable on the worker machine.
- Use `--adaptive` to start at one request per origin, increase by one after a fast batch and halve after failures, long responses or a robots delay. Use [resource monitoring](operations.md) and `--pressure FILE` to cap the batch at half the specified jobs from 75% pressure and one at 90%. The file must contain an integer percentage. Keep the monitor running.
- Select values with `--css SELECTOR`. The default selector is `title`. Keep the selector consistent across processes. Results do not include page bodies. Use the [bindings](integrations.md) for direct extraction on saved HTML.

By default, Spider reads `robots.txt` before every batch. To reduce repeat requests in a local `work` process, choose a short lifetime in milliseconds.

```sh
./spider frontier work sample-queue --css h1 --jobs 4 --robots-ttl-ms 30000
```

This command reuses a parsed policy for up to 30 seconds. A site can change its rules during that interval. Leave the option at zero when you need a fresh check for each batch. The maximum is 3,600,000 ms. Each worker keeps up to eight origins in memory and only reuses successful 2xx responses. Missing files, errors and expired policies trigger another lookup on the next batch. Restarting a worker clears its cache. Remote `execute` always checks the policy.

If `frontier work` reports `cannot open HTTPS pool`, it releases the unstarted batch and exits with code 2. Check the path and execute permissions for `--https-pool`, then run `work` again. Earlier batches stay committed. If the worker also reports a release failure, or the helper starts and the exchange fails, check `status` and wait for any active lease to expire.

A remote `execute` cannot change the queue. The coordinator can [release its claim](#release-an-abandoned-claim) once the remote worker has stopped.

A local worker can visit another ready origin while the first waits for its crawl delay. If only delayed work and live leases remain, `work` wakes at the next crawl deadline or lease expiry, whichever comes first. During longer waits it rechecks the schedule once a second for newly enqueued or released work. It releases the coordinator lock and ends the transaction before sleeping. If a remote worker claims one of two URLs on the same origin, a local worker waits for the claim to finish, expire, or return before fetching the remaining work. If every remaining task belongs to an active lease, `work` exits. A separate `claim` returns immediately when no work is ready.

On Linux and macOS, `work` reuses a SQLite connection across batches when the queue uses write-ahead logging (WAL). Each lease and its completion still commit separately with `synchronous=FULL`. You can check `status`, enqueue URLs, and run other workers during a fetch. Keep `frontier.db-wal` and `frontier.db-shm` with `frontier.db`, including after a crash. Stop all workers before moving or replacing a queue.

A page with 1,000 or more distinct outgoing links at a depth that requires discovery fails the visit to avoid silently publishing a partial list. A result row can use at most 1 MiB without links or 2 MiB with links. Enqueue commits up to 8,192 URLs or about 4 MiB per transaction. If a later batch fails, correct the input and resubmit it. Earlier commits remain in place.

On [1,024 small pages from one local site](https://github.com/mstuart/blood-spider/blob/main/benchmarks/frontier_https/), keeping HTTPS connections open reduced the median time at four jobs from 6.98 to 2.31 seconds. All batches still checked robots rules. A server that closes idle connections can reduce the benefit.

## Retry failed visits

Use `frontier requeue` to give transient failures another attempt after a crawl. Save the export first if you need the original errors. A requeued visit disappears from the export until a worker records its next result.

```sh
./spider frontier export sample-queue > before-retry.jsonl
./spider frontier requeue sample-queue --limit 25 --delay-ms 5000
./spider frontier status sample-queue
./spider frontier work sample-queue --css h1 --retries 0
```

The coordinator only changes the local queue. It selects Spider's timeout and transport failures and HTTP statuses 408, 429, 500, 502, 503, and 504. Robots denials, invalid URLs, content errors, limits, and unknown failures stay in the export. A retry batch checks `robots.txt` again even when the local worker uses a policy cache. Use the original selector when you resume. The worker's `--retries` setting controls additional requests within each visit.

If the final request for `robots.txt` times out while the lease is valid, Spider records `CrawlError.Timeout` for every visit in the batch. It skips the page requests and continues with other ready work. Use `requeue` to retry those visits.

If a valid `Retry-After` would outlast a live lease, the worker stops retrying the whole origin. It returns the responses already received, including the failed status. The coordinator saves them and sets the origin deadline in one transaction. Use `requeue` to retry those failures. When a robots crawl delay requires one request at a time, the remaining unsent visits stay pending without consuming the worker's visit budget. They can run after the deadline without `requeue`.

A positive `Crawl-delay` in `robots.txt` makes the worker send one page request at a time. If the next scheduled pause would reach the lease deadline, Spider saves the completed visits and leaves the rest pending. For example, a site requiring 60 seconds between requests needs at least 16 minutes for a batch of 16 visits. With the default ten-minute lease, a worker can continue that batch across leases. It waits for the origin deadline before taking more work from that site. Only completed visits count toward `--limit`.

If the lease expires during a request or before the coordinator accepts the reply, the whole batch stays pending. The same applies if the first scheduled request, a retry delay without a server hint, or a redirect cannot fit. Increase `--lease-ms` to cover at least one visit, including robots checks, delays and delivery of the reply. Run `work` again after the old lease expires.

The command processes failed rows in ascending task ID order. It returns JSON such as `{"requeued":25,"skipped_active":2,"next_after_id":83}`. It moves up to 100 visits by default. Set `--limit` from 1 to 1,000. Each call examines up to 1,000 failures. If `next_after_id` is positive, pass it as `--after-id` on the next call to continue the scan. Zero marks the end. To revisit failures skipped because another worker held their origin, run another pass from the beginning after that worker finishes.

The default delay is 1,000 ms from the start of the requeue transaction. Set `--delay-ms` from 0 to 60,000. The delay applies to all pending visits on the affected origin and never shortens an existing deadline. When a final transient response includes `Retry-After`, Spider 0.15 carries a valid delay of up to 60 seconds into the origin deadline. This applies to page and robots responses, even with `--retries 0`. A malformed or longer hint makes that visit ineligible for automatic requeue. Earlier workers didn't record these hints. Respect any longer wait before resubmitting a URL or retrying an older failure.

Each call commits its changes together. The same task moves from `failed` to `pending` with its URL, ID, remaining depth, and redirect count intact. After an interruption, check `status` and resume with `work`. Repeating `requeue` skips pending tasks and can select other failures. A visit that fails again needs another explicit requeue.

### Plan for the first retry on an older queue

Spider 0.51 creates an index of failed task IDs when you create a queue. It lets `requeue` skip long stretches of successful visits. The index costs space and each change into or out of the failed state updates it.

On an existing queue, the first `requeue` scans the queue once while holding the writer lock. Run it during a quiet period on large queues. If the transaction fails, the index and the retry changes roll back together. A later `requeue` tries the upgrade again. The cursor, active leases, and retry rules are unchanged.

## Upgrade a queue from 0.12

Stop all workers, then back up the closed queue directory. Upgrade the coordinator and workers together. The first `enqueue`, `claim`, `requeue`, or completed write builds counters from existing tasks in one transaction. Allow time for a scan on a large queue. Subsequent writes update the counters as they commit. You can read or export an older queue before migration. To roll back, restore the backup before starting older writers. They do not maintain the counters.

## Interpret an export

`status` counts uncompleted tasks in `pending`. The `leased` count is part of that number. A queue has finished when `pending` reaches zero. New seeds and discovered links can increase it again.

`export` reads one consistent snapshot. Rows follow insertion order, which can vary with concurrent imports. A successful page has its requested `url`, `id`, HTTP `status` and the selected `values`. An empty array can mean a successful response with no matches. Check `error` before using a row.

A permitted redirect stores its destination in `redirect` and counts as a successful request. Spider queues that destination at the same depth, once per canonical URL, and checks robots again before fetching it. A redirect to an existing task reuses that task. A chain can add up to five hops. A blocked destination or partial HTTP response fails only its own row.

Workers serialize short database operations and wait up to 15 seconds for a busy coordinator. A lease starts after the worker acquires the lock. A worker checks the remaining lease before waiting for a retry or a scheduled request. An interrupted batch can leave an active lease until it expires.

## Sync results while workers continue

Use `frontier changes` to update a local copy of the export. For example, task 2 can finish before task 1. Saving the largest task ID from `export` would skip task 1 when it finishes. Instead, save the last change sequence, `seq`.

```sh
./spider frontier changes sample-queue --limit 10
```

On the first call, Spider indexes existing results in discovery order. This requires write access and can hold up other workers during the initial scan. Enable tracking before starting a large crawl to avoid a long scan. After that, Spider assigns a sequence to each completion and requeue in the same transaction as the change. The index keeps one entry per affected task and stores no result payloads.

Each JSON line contains `seq`, task `id` and `result`. Replace that ID's saved row with `result`, or remove it when `result` is `null` because the visit returned to pending. Each call takes a fresh snapshot. If a retry finishes between calls, the newer result supersedes the retraction. You can see gaps in the sequence. Use the full export before a retry if you need the earlier errors.

Pass the last saved sequence as `--after N`, starting at zero. A sequence ahead of the queue fails. Each call returns up to 100 changes by default. Set `--limit` from 1 to 1,000. Empty output means you're caught up for this snapshot. Poll again as workers finish more tasks.

This Python example applies up to 16 changes per run. Run it again to resume. It saves the data and checkpoint together in a separate database so an interrupted update can safely repeat. Use a private directory and a separate destination for each queue. If you restore or replace the queue, start over with an empty destination.

```python
import json
import sqlite3
import subprocess

with sqlite3.connect("results.db") as db:
    db.execute("BEGIN IMMEDIATE")
    db.execute("CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY, result TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS checkpoint(seq INTEGER)")
    (after,) = db.execute("SELECT coalesce(max(seq), 0) FROM checkpoint").fetchone()
    rows = subprocess.check_output([
        "./spider", "frontier", "changes", "sample-queue",
        "--after", str(after), "--limit", "16",
    ])
    for line in rows.splitlines():
        item = json.loads(line)
        if item["result"] is None:
            db.execute("DELETE FROM pages WHERE id=?", (item["id"],))
        else:
            db.execute("INSERT OR REPLACE INTO pages VALUES(?,?)",
                       (item["id"], json.dumps(item["result"])))
        after = item["seq"]
    db.execute("DELETE FROM checkpoint")
    db.execute("INSERT INTO checkpoint VALUES(?)", (after,))
```

## Release an abandoned claim

If a remote worker stops before it sends a reply, the origin normally stays leased until the deadline. If you know the worker has stopped, return the **original claim** to the coordinator. You can do this even after restarting the coordinator. A release cannot stop a worker that is still making requests.

```sh
./spider frontier release sample-queue --delay-ms 5000 < claim.json
./spider frontier status sample-queue
```

Save the output of `frontier claim` as `claim.json` before sending work. Keep it private. A successful release prints the number of visits returned, for example `{"released":2}`. It clears the active lease in one transaction, keeps the same pending tasks and writes no results. The next claim has a higher ticket. The coordinator rejects late results, incomplete task lists, repeated releases and expired tickets. If completion races release, only one can commit.

The delay applies to this origin only. It defaults to 1,000 ms and accepts 0 through 60,000. Use a delay that respects the site's crawl policy. If you cannot confirm that the worker stopped or you lost the claim, let it expire.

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

Parallel claimants can share a queue. Capture each `claim` in a separate pipe or file and check its exit status before dispatch. On Linux, Spider writes lines up to 4,096 bytes in one operation when it can identify an anonymous pipe through `/proc`. Larger claims and other destinations can require multiple writes. Sharing stdout can mix parts of different claims.

If stdout fails before a complete claim could have reached the receiver, Spider tries to release that batch immediately. A message ending in `unissued claim released` means you can fix the output destination and retry. Discard any partial output. If delivery is uncertain, the process dies, or release fails, check `status` and let any active lease expire.

Replace the SSH host and directory before use. A claim of `null` means there is no work available right now. Other workers may still hold leases. Each lease covers one origin and defaults to ten minutes. Choose a lease long enough for the slowest permitted batch, including delays and retries. A worker that loses its lease can still have performed network requests. Delivery is at least once. A stale or repeated completion cannot overwrite the accepted result.

When a delay interrupts a sequence of requests, `execute` includes a `deferred` count for the unprocessed tasks at the end of the claim. Forward the complete reply unchanged. The coordinator checks the count, the delay and every task, including those with no result. For a `Retry-After` pause it checks the final retryable failure. When the next scheduled pause would reach the deadline, the reply also includes `crawl_delay_ms` from the robots policy. The coordinator checks that the worker already waited at least one full interval. Ordinary replies omit both fields.

Spider checks task identities, URL scope, remaining depth and ticket before committing an entire reply and newly discovered links in one transaction. No write transaction stays open during HTTP requests. When a worker dies, the next worker can take its tasks after expiration. A completed task with a recorded error stays in the export for review. A `work` exit code of 1 indicates completed failures, and 2 means an input, storage or worker protocol problem.

Use a private, trusted directory with mode `0700` on POSIX. The queue contains URLs and extracted data, which can be sensitive. Never open a queue supplied by another party or share the database over a network filesystem. Back up the entire directory after all workers stop. Each queue must use a single coordinator host and one Spider version.

## Retry a completion after a lost acknowledgment

If a connection drops while the coordinator runs `complete`, you may lose its exit status after it saves the results. To retry safely, save each worker reply in a separate private file. Use `--idempotent` on the first submission and every retry.

```sh
./spider frontier complete sample-queue --idempotent < reply.json
```

Run the same command with the **exact same bytes**, including any final newline. Exit code 0 means the coordinator accepted the reply on this attempt or an earlier one. A repeat leaves results, discovered links, origin deadlines and the change feed untouched. You can retry after a restart or lease expiry. This only applies to delivery of a saved reply. Running `execute` again can repeat network requests.

If the reply deferred some visits, workers can claim and finish those visits independently. Requeueing any **completed** visit in the reply invalidates the receipt for that batch. A changed reply, an expired claim with no receipt, or a repeat after a regular `complete` exits 2. Check `status` and `export` before resuming.

Spider creates the receipt table on the first successful opt-in completion, including in an existing queue. It stores a digest in the same transaction as the results and keeps at most one receipt per task. Without `--idempotent`, `complete` still rejects repeated replies.
