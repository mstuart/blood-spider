# How long does it take to retry a sparse failure?

On a large queue, most visits may already have succeeded. Version 0.51 keeps a partial SQLite index of failed IDs so the coordinator can seek past successful visits while holding the write lock. [Plan for the first retry on an older queue](../../docs/frontier.md#plan-for-the-first-retry-on-an-older-queue) before you upgrade.

## Time the command

The [saved run](results.json) uses 49,152 local tasks and three failures. Each `frontier requeue --limit 1` must skip a robots denial, requeue the timeout at ID 24,576 and return the cursor for the next call. A later transport failure remains failed. The test checks the CLI reply, counters, origin deadline, index and full queue contents on every trial.

| Starting queue | 0.50 ms | 0.51 ms | Paired 0.50 / 0.51 | 0.51 faster |
| --- | ---: | ---: | ---: | ---: |
| Each build has its own schema | 21.06 | 10.99 | 1.82 | 7/8 |
| Both start on the older schema | 24.30 | 64.28 | 0.37 | 1/8 |

Each row gives the median time from CLI invocation through exit, including startup, index creation when needed and commit. The ratio is the median of eight paired ratios. A value above one favors 0.51. The runner balances build and queue order. Copying each closed database and checking the results happen outside the timer. These are local, uncontended calls on recently copied files. They do not measure lock duration or waiting workers.

## Account for extra work

The populated, checkpointed database used 9,613,312 bytes before and 9,617,408 bytes after the index, a difference of +4,096 bytes. That excludes the WAL. More failures mean more index entries.

| SQLite operations | 0.50 | 0.51 with index | 0.51 first retry |
| --- | ---: | ---: | ---: |
| Fetch the next failed IDs | 147,491 | 39 | 39 |
| Check for another failure | 36,880 | 16 | 16 |
| Full retry transaction | 184,581 | 289 | 147,824 |
| Mark a pending visit successful | 49 | 56 | 56 |
| Mark a pending visit failed | 49 | 60 | 60 |

These are virtual machine instructions from Python's SQLite 3.53.1 progress callback. They explain the query plans without timing the instrumented SQL. The last two rows count individual updates on restored pending rows outside the retry transaction. They exclude commit and other completion work. Compare those costs with the reduction in reads if your queue rarely needs retries. Other SQLite builds and page layouts can change the counts.

## Repeat the comparison

Run from the repository root with Python 3.11 or later. The runner creates and closes temporary queues on the local filesystem. It sends no network requests. Choose a fresh output path.

```sh
g=benchmarks/frontier_retry
python3 -IBS "$g/test.py"
python3 -IBS "$g/run.py" --verify "$g/results.json"
python3 -IBS "$g/run.py" --before ./spider-0.50 --after ./spider-0.51 --run retry.json
python3 -IBS "$g/run.py" --verify retry.json
```

Verification checks the SQL against the checkout, validates every result and recomputes the reported medians. Use `--run` to exercise the binaries again.
