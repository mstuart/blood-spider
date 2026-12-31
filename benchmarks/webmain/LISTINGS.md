# Two archives recovered by the collection reader

Both collection modes recovered two previously empty pages. All other outputs matched Spider 0.31 on the 388 known WebMainBench pages. We had already inspected one of the two archives. These results measure a development change.

A layout wrapped the posts inside containers marked `not-footer`. Skipping either container removed every entry. Spider 0.32 checks the remaining class and ID tokens and still excludes a real footer or navigation region. The [collection guide](../../docs/collections.md) explains when to use this reader.

## Which outputs changed?

The counts include repetitions. Filtered output uses `--filter-controls`. Both commands include `--text --large-file`.

| Page digest | Mode | Reference words | Output words | Matching words | 0.31 word F1 | 0.32 word F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 74f6b8571882 | Plain | 2,277 | 2,335 | 2,274 | 0 | 0.9861 |
| 74f6b8571882 | Filtered | 2,277 | 2,289 | 2,274 | 0 | 0.9961 |
| 84829ddd8b3a | Plain | 3,286 | 3,286 | 3,286 | 0 | 1.0000 |
| 84829ddd8b3a | Filtered | 3,286 | 3,286 | 3,286 | 0 | 1.0000 |

## What changed across the full sample?

We scored each page separately and used the arithmetic mean. An empty result scores zero. Each mode completed without errors or timeouts. Some pages are individual articles, shops or help pages. For a sample selected specifically for listings, see the [WCXB comparison](../collections/).

| Pages | Mode | 0.31 word F1 | 0.32 word F1 | 0.31 four-token F1 | 0.32 four-token F1 | Empty in 0.31 | Empty in 0.32 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 176 | Plain | 0.8102 | 0.8102 | 0.7917 | 0.7917 | 1 | 1 |
| 176 | Filtered | 0.8230 | 0.8230 | 0.8050 | 0.8050 | 1 | 1 |
| 212 | Plain | 0.8028 | 0.8122 | 0.7853 | 0.7946 | 3 | 1 |
| 212 | Filtered | 0.8189 | 0.8283 | 0.8011 | 0.8105 | 3 | 1 |

## Verify or replay the comparison

From the repository root, run the offline checks with Python 3.12. The last command prints every changed output digest with the two sets of counts.

```sh
dir=benchmarks/webmain
python3 -I -B "$dir/test_listings.py"
python3 -I -B "$dir/listings.py" --verify "$dir/listings32.json" --previous "$dir/listings31.json"
```

For a full replay, use the [pinned dataset and dependencies](README.md#repeat-the-selection). Set `corpus` to the JSONL path and `py` to that environment's Python interpreter. Point `spider` to a 0.32 build. To test 0.31, use the earlier build and `listings31.json`.

```sh
"$py" -I -B "$dir/listings.py" --replay "$dir/listings32.json" --corpus "$corpus" --spider "$spider"
```

The [runner](listings.py) checks the complete corpus digest, selected IDs, input hashes and reference hashes before calling Spider. Reports store statuses, token counts and SHA-256 digests. A replay compares each output with the saved row so a different build can reproduce the result.
