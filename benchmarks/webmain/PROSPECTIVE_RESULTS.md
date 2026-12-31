# First comparison on 212 mixed pages from 147 sites

Trafilatura 2.4.0 extracted more of the reference text in Markdown. Its mean word F1 was **0.8699**. Spider 0.26.0 scored **0.8260** with `markdown --main --large-file`. The paired 95% interval for Spider minus Trafilatura ran from −0.0750 to −0.0116. This was the primary comparison.

Spider 0.26.0 recovered two Markdown conversions that failed in 0.25.0. One still failed. Both versions returned seven empty article results. Trafilatura led on plain text too, but the interval for this secondary comparison includes zero.

## How we kept the comparison separate

We selected the sites before reader development on [176 other pages](DEVELOPMENT.md). We then [published the protocol and binary hashes](https://github.com/mstuart/blood-spider/commit/ba79fa2) before running the readers on these 212 pages. We used the published Linux x86-64 executables. The first attempt completed without interruption. A second run matched all 1,272 statuses, counts and output digests. The [report](prospective-results.json) contains every page, including failures. These pages now count as development data.

The scores measure text overlap after rendering the Markdown. Four-token F1 also checks short sequences. The scores do not assess table structure, link destinations or code syntax. These are custom metrics on a subset of one dataset. They cannot establish a general ranking across the web.

## Reader results

Empty outputs, errors and timeouts count as zero. The last column counts zero-token predictions across all statuses.

| Reader | Format | Word F1 | Four-token F1 | OK | Empty | Error | Timeout | Zero tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.26.0 | Markdown | 0.8260 | 0.8079 | 211 | 0 | 1 | 0 | 1 |
| Spider 0.25.0 | Markdown | 0.8167 | 0.7986 | 209 | 0 | 3 | 0 | 3 |
| Trafilatura 2.4.0 | Markdown | 0.8699 | 0.8510 | 212 | 0 | 0 | 0 | 0 |
| Spider 0.26.0 | Text | 0.8433 | 0.8273 | 205 | 7 | 0 | 0 | 7 |
| Spider 0.25.0 | Text | 0.8433 | 0.8273 | 205 | 7 | 0 | 0 | 7 |
| Trafilatura 2.4.0 | Text | 0.8712 | 0.8531 | 212 | 0 | 0 | 0 | 0 |

## Paired results

Each difference is the mean of Spider 0.26.0 minus the comparator on individual pages, calculated before rounding. Higher, lower and equal count the pages where Spider 0.26.0 scored higher, lower or the same. For each interval we resampled sites with replacement 10,000 times, keeping pages from the same site together. The intervals have no adjustment for multiple comparisons.

| Format | Comparator | Difference | 95% interval | Higher | Lower | Equal |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| Markdown | Trafilatura 2.4.0 | -0.0439 | -0.0750 to -0.0116 | 43 | 162 | 7 |
| Markdown | Spider 0.25.0 | +0.0093 | +0.0000 to +0.0252 | 2 | 0 | 210 |
| Text | Trafilatura 2.4.0 | -0.0280 | -0.0615 to +0.0003 | 78 | 94 | 40 |
| Text | Spider 0.25.0 | +0.0000 | +0.0000 to +0.0000 | 0 | 0 | 212 |

| Format | Comparator | Status counts from comparator to Spider 0.26.0 |
| --- | --- | --- |
| Markdown | Trafilatura 2.4.0 | 1 ok → error, 211 ok → ok |
| Markdown | Spider 0.25.0 | 1 error → error, 2 error → ok, 209 ok → ok |
| Text | Trafilatura 2.4.0 | 7 ok → empty, 205 ok → ok |
| Text | Spider 0.25.0 | 7 empty → empty, 205 ok → ok |

## Check the results

From the repository root, verify the scoring code, trial identities, page membership, counts and summaries offline.

```sh
python3 -I -B benchmarks/webmain/prospective.py --check-freeze
python3 -I -B benchmarks/webmain/prospective.py --verify benchmarks/webmain/prospective-results.json
```

To recompute the predictions, follow the [protocol](PROSPECTIVE.md) with the original release archives and corpus. Use `--replay benchmarks/webmain/prospective-results.json`. Each prediction has its own digest so a change can be detected even if the scores match.
