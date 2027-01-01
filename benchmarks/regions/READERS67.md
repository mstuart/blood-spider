# Compare extraction in Spider 0.67

Use [`article`](../../docs/articles.md) to read a story, [`prose --markdown`](../../docs/query.md#read-the-body-of-a-story) to preserve links in a story, and [`markdown --focus`](../../examples/README.md#keep-links-with-their-definitions) to keep lists and references on a mixed page.

**Spider scored higher than Trafilatura 2.4.0 on 775 articles combined and on three mixed-page groups.** The 150-article group and two mixed-page categories favor Trafilatura. The [first WCXB comparison](../wcxb/mixed_sites/) used 0.66. We used its results to improve 0.67. The article and development comparisons use known pages. We froze a separate transfer check before running the readers.

## Did the improvements carry over to other sites?

On [102 pages from 92 other WCXB sites](../wcxb/transfer/), Spider led by site on word F1 (0.8460 vs 0.8133) and four-token F1 (0.8026 vs 0.7764). Trafilatura won 56 of 102 pages on word F1 and led on documentation and the only product page. Both readers returned text on every page without errors. The 95% interval for the site difference in word F1 includes zero (−0.0032 to +0.0735).

The first run and repeat gave identical page results. Trafilatura took 20.15× and 23.05× as long in the median pair. Spider retained about 10 MiB of PSS vs 35–36 MiB. This check uses the same collection as development. It cannot establish a lead on a new corpus.

## What changed on the 253 mixed pages?

On a glossary, the old reader kept the definitions and left out most of their links. Spider now keeps references with repeated definitions. It also keeps short lists that complete selected paragraphs and drops some unrelated menus, recommended products, and review panels. [Run a local example](../../examples/README.md#keep-links-with-their-definitions).

Compared with 0.66, word and four-token F1 each improved on 14 pages and fell on one. One forum reply gained an extra token without gaining a reference word. It lost three four-token matches. The other 238 scores stayed the same. On two product pages the reader removed more than 2,000 extra words each without losing a reference word. On two others it lost 19 and five reference words while removing unrelated text.

Spider led with equal weight per site and per page. With equal page weights, word F1 was 0.7928 against 0.7877 and four-token F1 was 0.7463 against 0.7330. The site-weighted word F1 difference was +0.0091, with a paired 95% interval of −0.0171 to +0.0353. **That interval includes zero.** The [first run with 0.66](../wcxb/mixed_sites/results.json) put Trafilatura ahead on page-weighted word F1.

The [development replay](../wcxb/mixed_sites/development.json) gives each site equal weight below. Spider returned one empty result on a documentation page with hidden content. Neither worker reported errors.

| WCXB page type | Pages | Spider word | Trafilatura word | Spider four-token | Trafilatura four-token |
| --- | ---: | ---: | ---: | ---: | ---: |
| Documentation | 35 | 0.8819 | 0.9224 | 0.8524 | 0.8860 |
| Forum | 54 | 0.7476 | 0.7197 | 0.6945 | 0.6496 |
| Product | 24 | 0.6502 | 0.7184 | 0.5973 | 0.6574 |
| Service | 140 | 0.8120 | 0.7885 | 0.7647 | 0.7355 |
| All 240 sites | 253 | 0.7924 | 0.7833 | 0.7455 | 0.7280 |

## Compare articles and mixed pages

Word F1 balances missing and extra words. Four-token F1 also checks that words stay together and in order. Higher is better. We use the same reader for every page in each row. Empty responses and errors stay in the scores.

| Workload | Spider word | Trafilatura word | Spider four-token | Trafilatura four-token |
| --- | ---: | ---: | ---: | ---: |
| [330 development articles](../wcxb/guides65/peer67.json) | 0.9449 | 0.9413 | 0.9470 | 0.9379 |
| [295 other known articles](../wcxb/guides65/peer67.json) | 0.9605 | 0.9442 | 0.9498 | 0.9350 |
| [150 previously scored articles](../wcxb/readers64/results67.json) | 0.9553 | 0.9681 | 0.9557 | 0.9609 |
| [All 775 articles above](../wcxb/guides65/cohorts67.json) | 0.9529 | 0.9476 | 0.9498 | 0.9412 |
| [388 mixed pages](../reader_throughput/all67.json) · prose Markdown | 0.8749 | 0.8623 | 0.8547 | 0.8426 |
| [5,593 mixed pages](focus67.json) · focus Markdown | 0.8466 | 0.8180 | 0.8236 | 0.7907 |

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

**Articles.** The [0.66 to 0.67 comparison](../wcxb/guides65/results67.json) recovered a newsletter with a styled initial in a linked headline. It matched 374 of 419 words, added 29, and missed 45. The other 774 article scores did not change. We pooled three groups after seeing the results. They share no domains. Each article has equal weight. Word F1 averages page scores, with zero for an empty reply. Article four-token F1 combines mean precision and mean recall. Empty predictions contribute to recall and have undefined precision. See the [scoring rules](../wcxb/readers64/#how-we-scored-the-pages).

The pooled word F1 difference was +0.0053. Resampling 754 domains 10,000 times gave a 95% interval of −0.0024 to +0.0124. This modest lead could reverse on new articles. WCXB © 2026 [Murrough Foley](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We selected subsets, kept the references, and calculated scores and hashes.

**WebMainBench.** The 388 Markdown pages from 305 sites carry equal weight. Spider won fewer pages and had larger gains. Their scores stayed the same as in 0.66. On the 5,593 pages with labeled regions, each of 4,611 sites counts equally. Compared with [0.66](focus66.json), word F1 rose on 19 pages and fell on four. Four-token F1 rose on 20 and fell on three. Spider gained 444 matching words and 549 four-token matches. Extra text hurt precision. We reran Spider on every page and reused the verified Trafilatura counts for this larger group. [Rerun both readers](PROSE.md#check-every-mixed-page-against-both-readers) with the 0.67 binary and `focus67.json`.

## Throughput and memory

We timed one logical CPU per pair with local inputs. The peers used the same documents and order for each pass. Retained proportional set size (PSS) measures how much memory each worker held between requests. It does not measure peak use. Variation across hosts and runs can be substantial.

| Warm workload | Spider pages/s | Trafilatura pages/s | Paired speedup | Spider PSS | Trafilatura PSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| [330 articles](../wcxb/guides65/peer67.json) | 617.0 | 36.2 | 16.6× | 14.9 MiB | 48.8 MiB |
| [295 articles](../wcxb/guides65/peer67.json) | 646.1 | 39.2 | 16.5× | 19.5 MiB | 41.3 MiB |
| [150 articles](../wcxb/readers64/results67.json) | 795.5 | 34.6 | 23.7× | 9.3 MiB | 35.2 MiB |
| [253 mixed pages](../wcxb/mixed_sites/development.json) | 352.6 | 15.6 | 22.3× | 32.5 MiB | 80.6 MiB |
| [388 mixed pages](../reader_throughput/retained67.json) | 410.0 | 25.4 | 16.6× | 43.7 MiB | 98.0 MiB |
| [128 sampled pages from the region study](efficiency67.json) | 813.6 | 34.6 | 23.9× | 7.7 MiB | 38.5 MiB |

The paired speedup is the median of elapsed-time ratios. Rates use median pass duration except on 388 pages, where we report the median of pass rates. The 150-article and 388-page memory measurements use separate passes. The 388-page measurement includes the Python client and the Spider process. The other mixed-page runs use persistent JSON Lines workers. All rates exclude downloads, startup, and scoring. Other jobs ran on this host. Two earlier client runs exhausted host threads before recording a workload. We staggered subsequent runs and repeated the complete workload with the final build.

### What did the changes cost?

On [12 pairs of the same 253 pages](../wcxb/mixed_sites/pair.json), focus took **9.4% longer** in 0.67 than in 0.66 by median elapsed-time ratio. It won three pairs. Median retained PSS rose from 30.4 to 32.3 MiB. The added checks improved precision overall while costing time and memory.

The [first article runs](../wcxb/guides65/results67.json) took 4.3% and 3.4% longer on 330 and 295 pages respectively. [Twelve additional pairs per group](../wcxb/guides65/repeat67.json) reversed both results. The 0.67 reader finished first in 11 and seven pairs, with median paired times 9.9% and 8.0% lower. On [388 prose pages](../reader_throughput/paired67.json), median throughput rose from 401.3 to 420.4 pages/s. Spider 0.67 won six of ten pairs. These timings vary enough to warrant a local comparison.

## How does Go Readability compare?

On [150 articles](../wcxb/guides65/go67.json), both native workers returned plain text. Go Readability 2.1.3 scored 0.9544 word and 0.9529 four-token F1. The interval for Spider’s word F1 lead includes zero. Go returned text on the article Spider missed. Spider processed 723.1 pages/s against 91.0 for Go and retained 8.8 MiB against 13.0 MiB.

On [388 mixed pages](../reader_throughput/peer_go/results67.json), Spider returned Markdown and Go returned plain text. [Go scored](../reader_throughput/go62.json) 0.8680 word and 0.8513 four-token F1. Spider processed 683.1 pages/s against 61.8 for Go. **Go retained less memory by default**, 21.5 MiB against 25.9 MiB. Both comparisons exclude the Python client.

We [reran four pairs](../reader_throughput/peer_go/trim67.json) with [512 KiB glibc thresholds](../../docs/query.md#reduce-worker-memory-on-linux) on the Spider process alone. Spider retained 10.9 MiB and processed 688.8 pages/s. Go retained 21.9 MiB and processed 66.8 pages/s. The setting is optional and Linux-specific. These runs cannot establish a speed improvement from changing allocator settings.

## Verify the reports

Run these commands from the repository root with Python 3.12. They recompute the saved scores and timing summaries without downloading any pages.

```sh
a=benchmarks/reader_throughput
r=benchmarks/regions
c=benchmarks/wcxb/readers64
g=benchmarks/wcxb/guides65
python3 -IBS "$g/replay.py" --pair 66-67 --verify "$g/results67.json"
python3 -IBS "$g/peer.py" --pair 66-67 --reference "$g/results67.json" --verify "$g/peer67.json"
python3 -IBS "$c/compare.py" --verify "$c/results67.json"
python3 -IBS "$g/go_peer.py" --reference "$c/results67.json" --verify "$g/go67.json"
python3 -IBS "$a/mixed.py" --pair 66-67 --verify "$a/mixed67.json"
python3 -IBS "$a/paired.py" --mixed "$a/mixed67.json" --pair 66-67 --verify "$a/paired67.json"
python3 -IBS "$r/development.py" --focus --verify "$r/focus67.json"
python3 -IBS "$r/compare_development.py" "$r/focus66.json" "$r/focus67.json"
python3 -IBS "$r/efficiency.py" --focus --reference "$r/focus67.json" --verify "$r/efficiency67.json"
python3 -IBS "$a/protocol.py" --all-known --prose --verify "$a/all67.json"
python3 -IBS "$r/compare_readers.py" "$a/all67.json" "$r/focus67.json"
python3 -IBS "$a/footprint.py" --report "$a/all67.json" --verify "$a/retained67.json"
python3 -IBS "$a/peer_go/compare.py" --reference "$a/all67.json" --verify "$a/peer_go/results67.json"
python3 -IBS "$g/cohorts.py" --pair 66-67 --verify "$g/cohorts67.json"
python3 -IBS "$g/repeat.py" --pair 66-67 --reference "$g/results67.json" --verify "$g/repeat67.json"
sites=benchmarks/wcxb/mixed_sites
python3 -IBS "$sites/test_development.py"
python3 -IBS "$sites/development.py" --verify "$sites/development.json"
python3 -IBS "$sites/test_pair.py"
python3 -IBS "$sites/pair.py" --verify "$sites/pair.json"
python3 -IBS "$a/peer_go/compare.py" --trim --reference "$a/all67.json" --verify "$a/peer_go/trim67.json"
```

## Measure a local build

Use the [pinned WCXB checkout and Python environment](../wcxb/guides65/) in `$work`. Keep the inputs and raw reader output outside Git. Use the same 0.67 executable in every run. Set `CPU` to one available logical CPU. Keep `g` from the verification commands above.

```sh
taskset -c "$CPU" python3 -IBS "$g/replay.py" --pair 66-67 \
  --measure "$work/results67.json" --previous ./spider-0.66.0 \
  --candidate ./spider --wcxb "$work/wcxb"
taskset -c "$CPU" "$py" -IB "$g/peer.py" --pair 66-67 \
  --reference "$work/results67.json" --measure "$work/peer67.json" \
  --spider ./spider --wcxb "$work/wcxb"
taskset -c "$CPU" python3 -IBS "$g/repeat.py" --pair 66-67 \
  --measure "$work/repeat67.json" --reference "$work/results67.json" \
  --previous ./spider-0.66.0 --candidate ./spider --wcxb "$work/wcxb"
```

[Run the 150-article comparison](../wcxb/readers64/#verify-or-rerun) once for each executable. Save the two reports as `150-old.json` and `150-new.json` in the same directory. Combine the reports only after all runs finish.

```sh
python3 -IBS "$g/cohorts.py" --pair 66-67 --directory "$work" \
  --previous "$work/150-old.json" --reference "$work/150-new.json" \
  --write "$work/summary.json"
```

Use the matching 150-page report for [Go on articles](../wcxb/guides65/GO.md). For [WebMainBench](READERS.md#run-the-comparison-again), pass `--pair 66-67` to the two-version prose scripts. Use the new 388-page report as the reference for [Go on mixed pages](../reader_throughput/peer_go/).


With the licensed WebMainBench Markdown sample in `$corpus`, the [Go worker](../reader_throughput/peer_go/#run-the-comparison) at `$work/worker`, and the new 388-page prose reference at `$work/all67.json`, run the following on Linux with glibc.

```sh
taskset -c "$CPU" "$py" -B "$a/mixed.py" --pair 66-67 --baseline ./spider-0.66.0 \
  --spider ./spider --corpus "$corpus" --measure "$work/mixed67.json"
taskset -c "$CPU" "$py" -B "$a/paired.py" --pair 66-67 --baseline ./spider-0.66.0 \
  --spider ./spider --corpus "$corpus" --worker-cpu --mixed "$work/mixed67.json" \
  --measure "$work/paired67.json"
taskset -c "$CPU" "$py" -B "$a/peer_go/compare.py" --trim --reference "$work/all67.json" \
  --spider ./spider --go "$work/worker" --corpus "$corpus" --measure "$work/trim67.json"
```

[Repeat the comparison on 253 pages](../wcxb/mixed_sites/#check-spider-067-on-the-same-pages). To compare worker costs between releases, use the two binaries recorded in the first comparison and development replay. The script rejects a different build or a changed output hash.

```sh
d=benchmarks/wcxb/mixed_sites
taskset -c "$CPU" "$py" -IB "$d/pair.py" --measure "$work/pair.json" \
  --before ./spider-0.66.0 --after ./spider --wcxb "$work/wcxb"
```
