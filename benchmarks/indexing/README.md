# Time repeated extraction against one baseline

A worker that checks a few keys against a large saved page benefits most from an index. Spider 0.22 builds the index when it reads the snapshot. The earlier worker rebuilt it for each page. With three keys per page and 750 saved rows, 0.22 took 1.32 ms per 32 pages at the median. It finished before 0.21 in all 36 paired rounds.

## Median wall time per 32 pages

| Task | Spider 0.21 | Spider 0.22 | Rounds won by 0.22 |
| --- | ---: | ---: | ---: |
| Schema only | 3.20 ms | 2.04 ms | 26/36 |
| Strict baseline | 3.23 ms | 3.00 ms | 23/36 |
| Recover at 75 | 3.88 ms | 3.62 ms | 23/36 |
| 3 of 750 keys | 5.45 ms | 1.32 ms | 36/36 |

A custom in-process lxml reader took **3.20 ms** on the recovery task. Spider 0.22 finished before it in 11 rounds. Both Spider versions used the same Python client and checked typed rows. The lxml reader already knew the labels and layouts. All three returned 222 correct prices and withheld 72. The [answer key](../checked/) explains which prices the schema-only and strict paths can publish. Speed alone cannot tell you whether a price is safe to use.

The two Spider builds returned the same values, keys and field statuses throughout. Smaller gains on these short tasks can vary with host load. Development probes showed mixed results on strict and recovery calls, especially during compilation. The table uses the first completed paired test of the final local release builds. The [archive](results.json) includes every observation and both binary hashes.

## What changed

- A batch with only a schema still validates values, keys, competing selectors and witnesses. It skips the label index and fingerprint work for direct hits when that information cannot affect the reply.
- A batch with a snapshot reuses its verified row positions. Each page still checks duplicate keys, limits and saved identity. Recovery requires the same keys in any order. Strict mode can process a subset.
- A page can reuse the owner, table and scope of each referenced column header. A duplicated identifier cannot supply a trusted name.

The [first three tasks](../associations/) have one worker per family of HTML fixtures. The last uses one strict worker with a saved layout of 750 keyed rows. Each of 32 pages presents three keys in a different part of that layout and a new integer fare. These are warm sessions. To include process startup in a comparison, see [one-shot calls and sessions](../sessions/).

## Compare individual replies

The [differential check](differential.py) sent 4,110 inputs through 30 streams using schema-only extraction, strict checks and three recovery thresholds. It includes malformed input, reordered and duplicate keys, optional fields, hidden content and conflicting witnesses. It also checks both supported snapshot version numbers. The two release builds produced [identical output bytes and exit codes](differential.json).

```sh
python3 -I -B benchmarks/indexing/differential.py /path/to/spider-0.21.0 ./spider
```

## Reproduce the comparison

Run the following from the 0.22.0 checkout with Python 3.12 and trusted release builds. The first command checks the archived results without lxml or either binary.

```sh
python3 -I -B benchmarks/indexing/run.py --verify
python3 -m pip install lxml==6.1.1
python3 -I -B benchmarks/indexing/run.py --compare /path/to/spider-0.21.0 ./spider > /tmp/indexing.json
python3 -I -B benchmarks/indexing/run.py --verify /tmp/indexing.json
```

The [runner](run.py) creates three sets of sessions. Each has one untimed warm-up and 12 timed rounds. It rotates the workloads, alternates the two Spider versions, and covers all six orders of the three recovery readers twice per set. The timer includes the client call and typed decoding. Recording, opening and closing sessions, fixture generation and answer checks happen outside it.

We ran local release builds on shared Linux x86-64 with an AMD EPYC 9V74, a four-CPU quota, CPython 3.12.14, lxml 6.1.1 and libxml2 2.14.6. The host recorded no quota throttles during the measurement. The test excludes network requests and browser rendering.
