# Resume an export when task 1 finishes last

A worker can finish task 1 after tasks 2 through 25,001. A consumer tracking only the largest exported task ID would miss the first result. The [queue guide](../../docs/frontier.md#sync-results-while-workers-continue) shows how to persist a change sequence with the data.

In this local fixture, a consumer already held 25,000 results. It needed one new record.

| Read after the late completion | Bytes on stdout |
| --- | ---: |
| `frontier export` | 3,052,911 |
| `frontier changes --after 25000` | 145 |

The first `changes` call built an index that grew this SQLite file by 528,384 bytes. Database growth depends on page allocation and free space. The initial import still reads every result. Each subsequent completion or requeue also updates the index. A consumer needing the entire history of intermediate states should keep its own event log. Spider retains the latest state of each task.

## Reproduce the comparison

Run these commands at the repository root with Python 3.12. The program creates its own temporary queue and uses no network. It creates completed rows directly in the fixture database, then submits the final task through the CLI. It retries the same cursor and compares the reconstructed records byte for byte with the full export.

```sh
python3 -I -B benchmarks/changes/run.py --spider ./spider
python3 -I -B benchmarks/changes/run.py --verify
```

The first command checks the binary and prints a report. Use `--size 100` for a shorter smoke test. The second regenerates the expected payloads and verifies the [recorded counts and digests](results.json) without a binary. Reproducing database growth requires a live run. The comparison measures bytes sent after initial synchronization. It excludes startup costs, disk traffic and elapsed time.
