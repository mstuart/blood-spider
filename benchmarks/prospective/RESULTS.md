# First comparison on 295 reserved articles

Trafilatura 2.4.0 had the highest observed mean word F1. Spider 0.22.0 scored **0.9287**, compared with **0.9442** for Trafilatura. The paired difference was −0.01549, with a 95% domain bootstrap interval from −0.03806 to +0.00561. The interval includes zero. A comparison on other domains could come out differently.

[Commit 9566449](https://github.com/mstuart/blood-spider/commit/9566449) fixed the protocol, source and executable hashes before the measurement. The first run completed on all 295 pages from 291 domains. The full reference commitment matched. No pages were replaced, no runs were interrupted and there were no protocol changes. See the [protocol](README.md), [measurements](results.json) and [checksums](results.sha256).

## What the scores show

| Reader | Mean word F1 | Mean precision | Mean recall | Exact | Empty | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.22.0 | 0.9287 | 0.9328 | 0.9477 | 57 | 6 | 0 |
| Spider 0.21.0 | 0.9287 | 0.9328 | 0.9477 | 57 | 6 | 0 |
| Trafilatura 2.4.0 | 0.9442 | 0.9464 | 0.9589 | 39 | 0 | 0 |

The two Spider versions produced identical counts, statuses and text digests on every page. Their paired difference was zero in every bootstrap sample. The improvements on [the earlier Dragnet cases](../unseen/body.md) did not change the results here.

Spider scored higher than Trafilatura on 140 pages, lower on 102 and the same on 53. A page count treats a narrow win and a large loss equally. The size of each difference matters for mean F1. Spider abstained on six pages and missed most reference words on four others. All six abstentions count as empty predictions with zero word F1.

| Reader | Four-token F1 | Required snippets found | Unwanted snippets included |
| --- | ---: | ---: | ---: |
| Both Spider versions | 0.9338 | 84.96% | 5.37% |
| Trafilatura 2.4.0 | 0.9350 | 86.47% | 4.84% |

Exact matches require the same case-sensitive word sequence. The primary metric counts words including repetitions and ignores order. The four-token comparison is sensitive to local word order. Each snippet percentage averages per-page rates on pages with labels in that category.

## Recheck the findings

Run `python3 -I -B benchmarks/prospective/run.py --verify` to recompute the summaries and intervals from the saved counts. [Replay the executable](README.md#verify-and-replay) to check the actual outputs. Subsequent work on these pages is development work. Keep the original measurements when comparing any changes.
