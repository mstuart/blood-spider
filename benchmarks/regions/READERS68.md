# Measure the cost of focused Markdown in Spider 0.68

Use [`markdown --focus`](../../examples/README.md#keep-links-with-their-definitions) for mixed pages with menus, lists, or glossary entries. Spider now records headings, navigation, and content elements during the first walk of the page. Later checks can skip unrelated elements. You can use the same command and output format as in 0.67.

**Spider took less time in 20 of 24 pairs on 253 mixed pages.** We checked every status and output hash against [the 0.67 run](../wcxb/mixed_sites/development.json), including one empty answer. The [5,593-page replay](focus68.json) also matched every 0.67 output. These are development comparisons. For the earlier, separately screened WCXB sites, see [the 0.67 transfer study](../wcxb/transfer/). We have no new independent article sample.

## What changed for a batch of 253 pages?

Both processes read the same saved HTML on a single logical CPU. Each run warmed both readers, varied page order, and alternated which reader went first. The time column shows the change in the median paired ratio. The throughput columns use median duration per reader, so their ratio can differ.

| Run | 0.67 pages/s | 0.68 pages/s | Paired time | 0.68 faster | Retained MiB, 0.67 → 0.68 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [First](../wcxb/mixed_sites/unchanged.json) | 314.4 | 388.8 | −20.6% | 10 of 12 | 32.5 → 31.7 |
| [Repeat](../wcxb/mixed_sites/unchanged-repeat.json) | 420.9 | 519.1 | −12.1% | 10 of 12 | 32.6 → 31.6 |

Individual elapsed-time ratios ranged from 0.46 to 2.06 on this shared host. In the slowest pair, Spider 0.68 took over twice as long. Measure your own pages before estimating a time budget.

## Compare articles and mixed pages

Word F1 balances missing and extra words. Four-token F1 also checks that words stay together and in order. Higher is better. We use the same reader for every page in each row. Empty responses and errors stay in the scores.

| Workload | Spider word | Trafilatura word | Spider four-token | Trafilatura four-token |
| --- | ---: | ---: | ---: | ---: |
| [330 development articles](../wcxb/guides65/peer68.json) | 0.9449 | 0.9413 | 0.9470 | 0.9379 |
| [295 other known articles](../wcxb/guides65/peer68.json) | 0.9605 | 0.9442 | 0.9498 | 0.9350 |
| [150 previously scored articles](../wcxb/readers64/results68.json) | 0.9553 | 0.9681 | 0.9557 | 0.9609 |
| [All 775 articles above](../wcxb/guides65/cohorts68.json) | 0.9529 | 0.9476 | 0.9498 | 0.9412 |
| [253 mixed pages](../wcxb/mixed_sites/cost.json) · focus Markdown | 0.7924 | 0.7833 | 0.7455 | 0.7280 |
| [388 mixed pages](../reader_throughput/all68.json) · prose Markdown | 0.8749 | 0.8623 | 0.8547 | 0.8426 |
| [5,593 mixed pages](focus68.json) · focus Markdown | 0.8466 | 0.8180 | 0.8236 | 0.7907 |

Each row below compares word F1 by page against Trafilatura. The empty columns count all missing responses. All reported error counts were zero.

| Workload | Wins | Losses | Ties | Spider empty | Trafilatura empty |
| --- | ---: | ---: | ---: | ---: | ---: |
| 330 articles | 138 | 136 | 56 | 4 | 0 |
| 295 articles | 144 | 96 | 55 | 0 | 0 |
| 150 articles | 66 | 55 | 29 | 1 | 0 |
| All 775 articles | 348 | 287 | 140 | 5 | 0 |
| 253 mixed pages | 119 | 131 | 3 | 1 | 0 |
| 388 mixed pages | 139 | 195 | 54 | 0 | 0 |
| 5,593 mixed pages | 2,857 | 2,512 | 224 | 0 | 1 |

### How does the scoring handle an empty article?

Each article counts once for word F1. For four-token F1, the [original method](../wcxb/readers64/#how-we-scored-the-pages) combines mean precision and mean recall. An empty reply contributes zero recall and has undefined precision. We also computed [mean four-token F1 by page](../wcxb/guides65/cohorts68.json), giving empty answers zero. Neither method changes which reader leads in any group.

| Articles | Spider four-token F1 by page | Trafilatura four-token F1 by page |
| --- | ---: | ---: |
| 330 | 0.9349 | 0.9291 |
| 295 | 0.9460 | 0.9277 |
| 150 | 0.9466 | 0.9575 |
| All 775 | 0.9414 | 0.9340 |

We combined the three article groups after seeing scores. They share no domains. The 95% interval for the difference in word F1 across the 754 domains runs from −0.0024 to +0.0124. Trafilatura 2.4.0 returned text on every article and led on the 150-page group.

The 253-page WCXB group weights each of 240 sites equally. The 95% interval for the difference in word F1 runs from −0.0171 to +0.0353. Trafilatura led on documentation and products. On WebMainBench, each of 388 prose pages counts equally. The 5,593-page comparison weights each of 4,611 sites equally and reuses verified Trafilatura counts. [Run both readers on all region pages](PROSE.md#check-every-mixed-page-against-both-readers) with the 0.68 executable and `focus68.json`.

## Compare throughput and retained memory

Each row compares warm local workers on the same inputs and logical CPU. We exclude startup, downloading, rendering, and scoring. Retained proportional set size (PSS) measures memory between requests. Peak use can be higher.

| Workload | Spider pages/s | Trafilatura pages/s | Trafilatura time / Spider time | Spider PSS | Trafilatura PSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| [330 articles](../wcxb/guides65/peer68.json) | 730.4 | 43.5 | 18.0× | 14.9 MiB | 45.0 MiB |
| [295 articles](../wcxb/guides65/peer68.json) | 737.4 | 46.7 | 16.2× | 19.0 MiB | 42.7 MiB |
| [150 articles](../wcxb/readers64/results68.json) | 874.4 | 46.4 | 19.4× | 8.5 MiB | 36.1 MiB |
| [253 mixed pages](../wcxb/mixed_sites/cost.json) | 477.1 | 19.4 | 25.2× | 31.5 MiB | 77.3 MiB |
| [388 mixed pages](../reader_throughput/retained68.json) | 496.3 | 29.3 | 16.6× | 43.5 MiB | 103.7 MiB |
| [128 pages sampled from the region study](efficiency68.json) | 1,156.1 | 41.1 | 27.9× | 7.5 MiB | 36.4 MiB |

Time ratios use the median of paired observations. Rates use median pass duration except for the 388-page comparison, which uses median pass rates. The 150-article and 388-page memory readings come from separate passes. The 388-page worker includes the Python client. Only the 128-page sample has timing data for the region study.

### Did the other readers get faster since 0.67?

Results varied. The [first runs](../wcxb/guides65/results68.json) took 16.0% less time on 330 articles and 21.1% more on 295. In [12 more pairs per group](../wcxb/guides65/repeat68.json), median time fell 3.4% on the 330 and rose 4.9% on the 295. Spider 0.68 finished first in seven and six pairs respectively. In [ten pairs on 388 prose pages](../reader_throughput/paired68.json) each version won five. These comparisons give little reason to switch versions for article or prose speed alone.

### How does Go Readability compare?

On [150 articles](../wcxb/guides65/go68.json), both native workers returned plain text. Go Readability 2.1.3 scored 0.9544 word and 0.9529 four-token F1 and returned text on the article Spider missed. Spider processed 908.2 pages/s and retained 8.3 MiB. Go processed 89.2 pages/s and retained 12.6 MiB.

On [388 mixed pages](../reader_throughput/peer_go/results68.json), Spider returned Markdown and Go returned plain text. [Go scored](../reader_throughput/go62.json) 0.8680 word and 0.8513 four-token F1. Spider processed 675.7 pages/s against 60.5 for Go. **Go used less retained memory by default**, 21.8 MiB vs 28.2 MiB. These native comparisons exclude the Python client.

With [optional 512 KiB glibc thresholds](../../docs/query.md#reduce-worker-memory-on-linux) on Spider alone, [four more pairs](../reader_throughput/peer_go/trim68.json) measured 7.5 MiB and 694.4 pages/s for Spider, 21.4 MiB and 66.3 pages/s for Go. The timings cannot isolate the effect of the allocator setting. Test memory on your own host.

## Verify the reports

Run from the repository root using Python 3.12. Verification checks the reports without reading any saved pages.

```sh
a=benchmarks/reader_throughput
r=benchmarks/regions
c=benchmarks/wcxb/readers64
g=benchmarks/wcxb/guides65
python3 -IBS "$g/replay.py" --pair 67-68 --verify "$g/results68.json"
python3 -IBS "$g/peer.py" --pair 67-68 --reference "$g/results68.json" --verify "$g/peer68.json"
python3 -IBS "$c/compare.py" --verify "$c/results68.json"
python3 -IBS "$g/go_peer.py" --reference "$c/results68.json" --verify "$g/go68.json"
python3 -IBS "$a/mixed.py" --pair 67-68 --verify "$a/mixed68.json"
python3 -IBS "$a/paired.py" --mixed "$a/mixed68.json" --pair 67-68 --verify "$a/paired68.json"
python3 -IBS "$r/development.py" --focus --verify "$r/focus68.json"
python3 -IBS "$r/compare_development.py" "$r/focus67.json" "$r/focus68.json"
python3 -IBS "$r/efficiency.py" --focus --reference "$r/focus68.json" --verify "$r/efficiency68.json"
python3 -IBS "$a/protocol.py" --all-known --prose --verify "$a/all68.json"
python3 -IBS "$r/compare_readers.py" "$a/all68.json" "$r/focus68.json"
python3 -IBS "$a/footprint.py" --report "$a/all68.json" --verify "$a/retained68.json"
python3 -IBS "$a/peer_go/compare.py" --reference "$a/all68.json" --verify "$a/peer_go/results68.json"
python3 -IBS "$g/cohorts.py" --pair 67-68 --verify "$g/cohorts68.json"
python3 -IBS "$g/repeat.py" --pair 67-68 --reference "$g/results68.json" --verify "$g/repeat68.json"
sites=benchmarks/wcxb/mixed_sites
python3 -IBS "$sites/test_unchanged.py"
sha=448497b6801985bac25e29ef24469d2dd14620103180ac38beb33d7c52e589fb
python3 -IBS "$sites/unchanged.py" --verify "$sites/unchanged.json" --after-sha256 "$sha"
python3 -IBS "$sites/unchanged.py" --verify "$sites/unchanged-repeat.json" --after-sha256 "$sha"
python3 -IBS "$sites/test_cost.py"
python3 -IBS "$sites/cost.py" --verify "$sites/cost.json" --after-sha256 "$sha"
python3 -IBS "$a/peer_go/compare.py" --trim --reference "$a/all68.json" --verify "$a/peer_go/trim68.json"
```

## Measure a local build

Use the [pinned WCXB checkout and Python environment](../wcxb/guides65/) in `$work`. Keep the inputs and raw reader output outside Git. Use the same 0.68 executable in every run. Set `CPU` to one available logical CPU. Keep `g` and `a` from the verification commands above. Prefix the linked 150-, 388-, and 128-page measurements with `taskset -c "$CPU"` too. We pinned those processes in the shell. Their JSON reports do not record the CPU number.

```sh
taskset -c "$CPU" python3 -IBS "$g/replay.py" --pair 67-68 \
  --measure "$work/results68.json" --previous ./spider-0.67.0 \
  --candidate ./spider --wcxb "$work/wcxb"
taskset -c "$CPU" "$py" -IB "$g/peer.py" --pair 67-68 \
  --reference "$work/results68.json" --measure "$work/peer68.json" \
  --spider ./spider --wcxb "$work/wcxb"
taskset -c "$CPU" python3 -IBS "$g/repeat.py" --pair 67-68 \
  --measure "$work/repeat68.json" --reference "$work/results68.json" \
  --previous ./spider-0.67.0 --candidate ./spider --wcxb "$work/wcxb"
```

[Run the 150-article comparison](../wcxb/readers64/#verify-or-rerun) once for each executable. Save the two reports as `150-old.json` and `150-new.json` in the same directory. Combine the reports only after all runs finish.

```sh
python3 -IBS "$g/cohorts.py" --pair 67-68 --directory "$work" \
  --previous "$work/150-old.json" --reference "$work/150-new.json" \
  --write "$work/summary.json"
```

Use the matching 150-page report for [Go on articles](../wcxb/guides65/GO.md). For [WebMainBench](READERS.md#run-the-comparison-again), pass `--pair 67-68` to the two-version prose scripts. Use the new 388-page report as the reference for [Go on mixed pages](../reader_throughput/peer_go/).

Set `corpus` to the path of the licensed `WebMainBench_545.jsonl` file with saved HTML. Build the [Go worker](../reader_throughput/peer_go/#run-the-comparison) at `$work/worker`. Use the 388-page `$out/pages.json` from the WebMainBench commands above as the reference. Run the following on Linux with glibc.

```sh
taskset -c "$CPU" "$py" -B "$a/mixed.py" --pair 67-68 --baseline ./spider-0.67.0 \
  --spider ./spider --corpus "$corpus" --measure "$work/mixed68.json"
taskset -c "$CPU" "$py" -B "$a/paired.py" --pair 67-68 --baseline ./spider-0.67.0 \
  --spider ./spider --corpus "$corpus" --worker-cpu --mixed "$work/mixed68.json" \
  --measure "$work/paired68.json"
taskset -c "$CPU" "$py" -B "$a/peer_go/compare.py" --trim --reference "$out/pages.json" \
  --spider ./spider --go "$work/worker" --corpus "$corpus" --measure "$work/trim68.json"
```

For the [253 development pages](../wcxb/mixed_sites/), use the archived 0.67 binary and a 0.68 build. The scripts reject any change to a saved response or status. Set `sha` to the SHA-256 digest of your 0.68 executable for these fresh runs.

```sh
sites=benchmarks/wcxb/mixed_sites
sha=$(sha256sum ./spider | cut -d' ' -f1)
for run in unchanged unchanged-repeat; do
  taskset -c "$CPU" "$py" -IB "$sites/unchanged.py" --measure "$work/$run.json" \
    --before ./spider-0.67.0 --after ./spider --wcxb "$work/wcxb" --after-sha256 "$sha"
done
taskset -c "$CPU" "$py" -IB "$sites/cost.py" --measure "$work/cost.json" \
  --spider ./spider --wcxb "$work/wcxb" --after-sha256 "$sha"
```

WCXB © 2026 Murrough Foley, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the [WebMainBench source and terms](../webmain/). Keep licensed inputs outside Git.
