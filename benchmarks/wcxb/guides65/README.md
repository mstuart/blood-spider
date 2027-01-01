# When can Spider recover an empty article?

**Spider 0.65 recovered two of the eight articles it skipped in 0.64.** It still trails Trafilatura on mean word F1 in the group that informed these fixes. It scores higher on four-token F1 in that group and on both measures in the separate 295-article group.

| Previously skipped page | Why Spider missed it | What 0.65 returned |
| --- | --- | --- |
| `0354` | A guide used a table instead of prose in a middle section. | All 1,722 reference words and 65 extra words. It matched 1,713 of 1,719 four-token sequences and included 71 extra sequences. |
| `4180` | A section heading kept the reader from checking a populated placeholder. | All 1,499 reference words and 1,496 four-token sequences in order. No extra words. |

Both pages now include all four required snippets and no unwanted snippets. The other 623 articles retained identical text hashes and statuses. No page lost word F1. No reader reported an error. [Try both layouts offline](../../../examples/README.md#read-a-guide-and-a-service-notice).

| Articles | Reader | Word F1 | Four-token F1 | Abstentions |
| --- | --- | ---: | ---: | ---: |
| 330 | Spider 0.64 | 0.93036 | 0.93738 | 8 |
| 330 | Spider 0.65 | 0.93637 | 0.94052 | 6 |
| 330 | Trafilatura 2.4.0 | 0.94126 | 0.93785 | 0 |
| 295 | Spider 0.64 and 0.65 | 0.96049 | 0.94985 | 0 |
| 295 | Trafilatura 2.4.0 | 0.94419 | 0.93504 | 0 |

The two pages used to develop the fixes explain the entire gain. Mean word F1 rose by 0.00600 on the 330 articles. The paired 95% interval was 0 to +0.01499. Compared with Trafilatura, the difference was −0.00490 (−0.02054 to +0.00881) on 330 articles and +0.01630 (+0.00718 to +0.02689) on 295.

Both cohorts come from the WCXB development split. We used the [330 articles on 320 domains](../../reserved/README.md) to diagnose missing articles. The [other 295 articles on 291 domains](../../prospective/README.md) were scored in earlier releases. Their domains are disjoint. These are historical regression checks and cannot establish accuracy on new sites or rejection of non-articles.

## Scoring

The [WCXB protocol](../PROTOCOL.md) describes the model-assisted, human-reviewed references and potential annotation bias. WCXB © 2026 [Murrough Foley](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We kept the original selections and references unchanged and publish derived counts and hashes.

For every article and binary we ran `article FILE --text` in a fresh process with a 30-second timeout. The saved HTML stayed in memory. We reused the Trafilatura 2.4.0 rows from both original comparisons after verifying the archive hashes, inputs, and scores. Those runs disabled comments.

Mean word F1 counts repeated lowercase words per page, with zero for failures and abstentions. Four-token F1 combines average precision and recall for case-sensitive token sequences. Its precision excludes empty predictions. Exact matches require identical case-sensitive token sequences. The report includes separate paired 95% intervals for mean word F1 differences. We resampled entire domains 10,000 times with replacement, using the original seeds 1700 and 2200 respectively.

## Worker measurements

| Articles | 0.64 pages/s | 0.65 pages/s | 0.64 PSS (KiB) | 0.65 PSS (KiB) | Median paired time ratio (0.65 / 0.64) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 330 | 504.8 | 458.9 | 18,753 | 15,700.5 | 1.102 |
| 295 | 561.2 | 516.7 | 20,462.5 | 15,288 | 0.984 |

Spider 0.65 took longer in three of four rounds on 330 articles and two of four rounds on 295. The median paired time increased by 10.2% on 330. Retained memory fell in both comparisons. Other builds and benchmarks shared the host. The last column takes the median of the four within-round time ratios. Throughput uses each version's own median time, so the two comparisons can point in different directions. These short runs do not establish a speed advantage.

The two versions ran one at a time on one Linux CPU. In each of four rounds both readers received the same shuffled pages. The starting reader alternated. Each fresh `batch article` worker completed one untimed pass before the timed pass. We compared every text and status with the single-page result, ignoring trailing newlines. Repeated passes had to produce identical text and status.

The controller timed each pre-encoded JSON request from write through reply, with one page in flight. Throughput divides the page count by the median pass duration. Retained proportional set size (PSS) is the median of four end-of-pass readings from `/proc/PID/smaps_rollup`. These measurements exclude startup and scoring. They depend on host load and do not measure peak memory.

## Verify or repeat

From the repository root, run the synthetic tests and verify the [saved report](results.json) with Python 3.12. Only the standard library is required. In the report, `previous` means Spider 0.64 and `candidate` means Spider 0.65. Within each group, `rows` follows the order of `ids` and uses the top-level `columns`. Each entry in `passes` records the two workers in execution order with elapsed nanoseconds and retained KiB.

```sh
dir=benchmarks/wcxb/guides65
python3 -I -B "$dir/test_replay.py"
python3 -I -B "$dir/replay.py" --verify "$dir/results.json"
```

For a new measurement, [fetch the pinned WCXB repository](../README.md#replay-a-release-binary) into `$work/wcxb` and supply both trusted executables. Choose an available CPU on Linux and a new output path. The run uses the local Git objects offline.

```sh
taskset -c 1 python3 -I -B "$dir/replay.py" --measure "$work/guides.json" \
  --previous ./spider-0.64.0 --candidate ./spider-0.65.0 --wcxb "$work/wcxb"
python3 -I -B "$dir/replay.py" --verify "$work/guides.json"
```

## Compare against Trafilatura directly

We also [ran both readers again](peer.json) on all 625 saved pages. Each used one worker at a time, with the order reversed every round. Each worker made a full warm-up pass and then a timed pass. Every score, status, and text hash matched the corresponding CLI or archived result. The table above includes all pages.

| Articles | Spider pages/s | Trafilatura pages/s | Paired speedup | Spider PSS | Trafilatura PSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| 330 | 470.1 | 27.3 | 17.28× | 14.2 MiB | 46.7 MiB |
| 295 | 562.3 | 29.5 | 19.69× | 17.1 MiB | 40.7 MiB |

Spider finished first in all eight pairs. Speedup uses the median of Trafilatura time divided by Spider time within each pair. Each reader received the same HTML as one JSON string per line. We timed writes through full replies, excluding decoding and scoring. We sampled each worker’s PSS after the timed pass. Other jobs on the host could affect both elapsed time and the fraction of shared pages charged to a worker.

[Compare both native readers on 150 other articles](GO.md), including where Go Readability found text and Spider abstained.

Use the Python environment from the [150-article protocol](../readers64/#verify-or-rerun) and the matching Spider binary and `guides.json` from the previous step. Verification of the saved reports works offline with the standard library.

```sh
python3 -IBS "$dir/test_peer.py"
python3 -IBS "$dir/peer.py" --verify "$dir/peer.json"
taskset -c 1 "$py" -IB "$dir/peer.py" --measure "$work/peer.json" \
  --reference "$work/guides.json" --spider ./spider-0.65.0 --wcxb "$work/wcxb"
python3 -IBS "$dir/peer.py" --verify "$work/peer.json" --reference "$work/guides.json"
```

## Compare worker CPU time

The first four pairs showed a slowdown on 330 articles. We repeated the comparison with [12 fresh pairs per group](repeat.json) after the native build finished. The worker that went first alternated. We kept all 24 pairs, including those where 0.65 took longer. Every page matched its recorded CLI text hash and status after accounting for the CLI’s final newline.

| Articles | Median paired elapsed time, 0.65 / 0.64 | Median paired worker CPU, 0.65 / 0.64 | 0.65 faster by elapsed time | 0.65 used fewer CPU ticks |
| --- | ---: | ---: | ---: | ---: |
| 330 | 1.024 | 1.000 | 5 of 12 | 5 of 12, two ties |
| 295 | 1.100 | 1.084 | 5 of 12 | 5 of 12 |

The 330-page time penalty fell from 10.2% to 2.4%. On the 295 pages the median changed direction. Spider 0.65 took 10.0% longer in the repeat. The CPU measurements also varied. We cannot infer a consistent cost for new sites from these pairs.

Elapsed time sums request writes through complete replies. Worker CPU adds user and kernel time across the pass using Linux process counters. It excludes the controller. CPU measurements have a resolution of one system tick. The report stores the tick rate and each observation as reader, elapsed nanoseconds, CPU ticks, and retained KiB.

```sh
python3 -IBS "$dir/test_repeat.py"
python3 -IBS "$dir/repeat.py" --verify "$dir/repeat.json"
taskset -c 0 python3 -IBS "$dir/repeat.py" --measure "$work/repeat.json" \
  --reference "$work/guides.json" --wcxb "$work/wcxb" \
  --previous ./spider-0.64.0 --candidate ./spider-0.65.0
python3 -IBS "$dir/repeat.py" --verify "$work/repeat.json" --reference "$work/guides.json"
```
