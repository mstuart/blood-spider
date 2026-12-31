# Recovering six empty articles

Spider 0.32 returned text for all 1,171 DAnIEL news pages. Word F1 averaged across 385 sites rose from **0.8785 to 0.8864**. The other 1,165 articles matched Spider 0.28 in status, counts and output hash.

We used the [first results](RESULTS.md) to investigate the six misses. They are now development examples. Use the first comparison for performance on unfamiliar sites. These pages date from 2011–2012.

## What changed?

When the normal reader finds no body, it checks for a single substantial passage inside an unusual heading or table layout. It compares titles and looks for signs of prose. It can skip a rights notice and a linked invitation at the end. See [how to inspect an article](../../docs/articles.md).

Each score is the mean of per-page F1 values. The site averages give equal weight to publishers. The four-token metric checks local word order.

| Reader | Word by site | Word by page | Four-token by site | Four-token by page | Empty | Errors | Timeouts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.28 | 0.8785 | 0.8917 | 0.8698 | 0.8839 | 6 | 0 | 0 |
| Spider 0.32 | 0.8864 | 0.8967 | 0.8777 | 0.8888 | 0 | 0 | 0 |

## Where is text still missing?

The three counts are reference tokens, extracted tokens and tokens in both, including repetitions. The six outputs improved, but none matched its reference exactly. Trafilatura retained more of the two Russian references. Its scores come from the original run with version 2.4.0.

| Page digest | Language | Reference | Output | Matched | 0.28 word F1 | 0.32 word F1 | Trafilatura word F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1c6e5c8b06c3 | Polish | 312 | 329 | 306 | 0.0000 | 0.9548 | 0.9300 |
| 379cca52fb4d | Chinese | 266 | 244 | 244 | 0.0000 | 0.9569 | 0.7652 |
| 3d929e8ab995 | Russian | 140 | 131 | 131 | 0.0000 | 0.9668 | 0.9859 |
| 463d86ce78c5 | Chinese | 383 | 366 | 366 | 0.0000 | 0.9773 | 0.8393 |
| 92a0594eab96 | Russian | 170 | 159 | 159 | 0.0000 | 0.9666 | 0.9884 |
| a868fe357e6a | Chinese | 540 | 524 | 524 | 0.0000 | 0.9850 | 0.3462 |

## Verify the comparison

Run these commands at the repository root to verify the [recorded changes](development.json) against the frozen report and recompute both tables' source counts. This step does not read the source pages.

```sh
python3 -I -B benchmarks/daniel/test_development.py
python3 -I -B benchmarks/daniel/development.py --verify benchmarks/daniel/development.json
```

For a full replay, [download and verify the pinned archive](README.md#reproduce-the-audit). Keep the same `work` directory. Use Spider 0.32.0 and the [experiment environment](EXPERIMENT.md#before-scoring). We ran the reader with network connections blocked. The scorer checks every article, including unchanged output hashes. It permits a different CLI version so you can check a later build.

```sh
python3.12 -m venv "$work/replay"
py="$work/replay/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt
"$py" -I -B benchmarks/daniel/development.py \
  --replay benchmarks/daniel/development.json \
  --archive "$work/waddle.tar.gz" --spider ./spider
```

To record a new comparison, replace `--replay benchmarks/daniel/development.json` with `--measure "$work/changes.json"`. Each run compares with the original 0.28 results.
