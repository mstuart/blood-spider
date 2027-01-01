# Compare Spider 0.69 with Trafilatura and Go Readability

Use [`article`](../../docs/articles.md) for one story. Try [`--resolve-streams`](../../examples/README.md#recover-a-story-from-saved-fragments) if the body is empty and the saved HTML contains the missing paragraphs. Use [`markdown --focus`](../../docs/pages/api.md#choose-a-markdown-reader) for a page with several kinds of content.

**The retry recovered one of five missing articles.** It left 774 answers unchanged and cost 3.9% more time in the median pair. Trafilatura 2.4.0 returned text on all 775 articles and led on the 150-article group. Spider led on the combined group. Both findings concern previously measured pages.

We used local copies of Murrough Foley’s [Web Content Extraction Benchmark (WCXB)](../wcxb/) under CC BY 4.0 and OpenDataLab’s [WebMainBench](../webmain/) under Apache 2.0. The [region study](README.md) uses cleaned HTML and text derived from labeled regions. The reports contain counts and digests. The saved pages and reference text stay outside this repository.

## What changed on articles?

Spider 0.69 now recognizes repeated screen layouts, sections disabled at every standard Elementor breakpoint, and lists of related posts. The [default reader](../wcxb/guides65/article69.json) changed three answers compared with 0.68. All three improved on both measures. It removed 6,711 extra words at the cost of 16 additional missed reference words. With the retry enabled, a fourth story matched all 794 reference words and 791 four-token sequences.

Every page gets equal weight. Word F1 balances extra and missing words. Four-token F1 tests whether consecutive words stay together. We average F1 per page for **both** measures. Every empty answer or reader error scores zero. The [older four-token summary](READERS68.md#how-does-the-scoring-handle-an-empty-article) also reports a different aggregation of precision and recall.

| WCXB articles | Spider word | Trafilatura word | Spider four-token | Trafilatura four-token | Empty, Spider / peer |
| --- | ---: | ---: | ---: | ---: | ---: |
| 330 development pages | 0.9497 | 0.9413 | 0.9397 | 0.9291 | 4 / 0 |
| Same 330 with retry | 0.9527 | 0.9413 | 0.9427 | 0.9291 | 3 / 0 |
| 295 other pages | 0.9605 | 0.9442 | 0.9460 | 0.9277 | 0 / 0 |
| 150 previously scored pages | 0.9553 | 0.9681 | 0.9466 | 0.9575 | 1 / 0 |
| All 775, default | 0.9549 | 0.9476 | 0.9434 | 0.9340 | 5 / 0 |
| All 775 with retry | 0.9562 | 0.9476 | 0.9447 | 0.9340 | 4 / 0 |

Spider’s default reader won 349 pages on word F1, lost 286, and tied 140. The retry moved one loss to a tie. Both readers finished without errors. Neither Spider mode changed any answer in the 295- or 150-page groups.

We used the 330 pages to improve the reader. The other groups stayed separate during this work. We decided to combine the three groups after earlier comparisons. No new independent article sample was available. The [10,000 paired bootstrap draws](../wcxb/guides65/article69-intervals.json) resample the 754 sites and keep all pages for each sampled site together. They measure variation across these sites and cannot account for tuning on known pages.

| Spider minus Trafilatura, 95% interval | Word F1 | Four-token F1 |
| --- | ---: | ---: |
| Default | −0.0007 to +0.0148 | +0.0010 to +0.0174 |
| With retry | +0.0011 to +0.0157 | +0.0027 to +0.0183 |

## What changed on mixed pages?

On [253 WCXB development pages](../wcxb/mixed_sites/focus69.json), Spider kept more closing paragraphs on two pages and removed a form choice list on a third. Word F1 rose on all three. The remaining 250 answers matched 0.68. On [102 pages from 92 other sites](../wcxb/transfer/), every output and status matched 0.68. The latter sites were screened separately for the first test in 0.67. This run reuses them for evaluation.

| Mixed pages | Spider word | Trafilatura word | Spider four-token | Trafilatura four-token | Empty, Spider / peer |
| --- | ---: | ---: | ---: | ---: | ---: |
| 253 WCXB · focus | 0.7935 | 0.7833 | 0.7466 | 0.7280 | 1 / 0 |
| 102 WCXB · focus | 0.8460 | 0.8133 | 0.8026 | 0.7764 | 0 / 0 |
| [388 WebMainBench pages](../reader_throughput/all69.json) · prose | 0.8749 | 0.8623 | 0.8547 | 0.8426 | 0 / 0 |
| [5,593 WebMainBench pages](focus69.json) · focus | 0.8466 | 0.8180 | 0.8236 | 0.7907 | 0 / 1 |

The focus rows weight each site equally. The prose row weights each page equally. All mixed runs had zero errors. Keep the WebMainBench groups separate because their pages can overlap.

* On 253 pages Spider won 119, lost 131, and tied 3 on word F1. On 102 pages it won 46 and lost 56. Trafilatura won more pages in both groups. The 95% intervals for Spider’s word F1 advantage by site include zero in both groups, from −0.0159 to +0.0363 and from −0.0032 to +0.0735.
* On 388 pages Spider won 139, lost 195, and tied 54. On 5,593 pages Spider won 2,858, lost 2,511, and tied 224. Five focused outputs changed compared with 0.68. All five improved on both measures.

We replayed Trafilatura on all 5,593 pages. A parallel run stopped on a mismatch while the host was running out of process slots. The [serial replay](replay_peer.py) reproduced every archived token count, status, and output digest with the same reader settings and timeout. We could not determine the cause of the first mismatch.

## What did each reader cost?

We used one logical CPU per comparison. The WCXB workers read every saved page once to warm up. We then ran all six reader orders, with a different page order each round. Each reader saw the same pages in the same order within a round. These timings exclude startup, scoring, downloads, and browser rendering.

| Workload | Spider pages/s | Trafilatura pages/s | Spider PSS | Trafilatura PSS |
| --- | ---: | ---: | ---: | ---: |
| [775 articles](../wcxb/guides65/article69.json) · default | 685.9 | 41.3 | 15.2 MiB | 48.7 MiB |
| Same articles with retry | 666.9 | 41.3 | 15.2 MiB | 48.7 MiB |
| [253 mixed pages](../wcxb/mixed_sites/focus69.json) · focus | 442.7 | 17.6 | 26.9 MiB | 79.7 MiB |
| 102 other pages · focus | 685.3 | 31.8 | 5.9 MiB | 36.3 MiB |
| [128 sampled pages](efficiency69.json) · focus | 851.6 | 36.7 | 7.5 MiB | 39.3 MiB |
| [388 mixed pages](../reader_throughput/retained69.json) · prose | 461.4 | 28.2 | 47.3 MiB | 133.2 MiB |

PSS is proportional set size, a measure of retained memory that divides shared pages among processes. Peak memory can be higher. The WCXB comparison ran three workers together. The article workers shared one Spider binary. For the 388-page [throughput run](../reader_throughput/all69.json), both Python clients count toward elapsed time. We sampled memory in four separate fresh pairs after the second pass. Only the 128-page sample has timing data for the 5,593-page study.

On 253 pages Spider 0.69 finished faster than 0.68 in five of six pairs. On the 388-page prose workload the two versions returned [identical answers](../reader_throughput/mixed69.json). In the [first ten pairs](../reader_throughput/paired69.json), 0.68 finished faster eight times. Median worker CPU time rose from 420 to 455 ms per pass. We [repeated the ten pairs](../reader_throughput/paired69-repeat.json) without other comparison jobs. Spider 0.69 finished faster in 2 of ten. Median worker CPU time was 465 ms in 0.68 and 465 ms in 0.69. The time to process your pages can vary with host load.

## Where did Go Readability lead?

On [150 articles](../wcxb/guides65/go69.json), Go Readability 2.1.3 scored 0.9544 word F1 and returned text on the page Spider missed. Spider scored 0.9553. The two native workers returned plain text. Spider processed 932.0 pages/s and retained 8.3 MiB. Go processed 96.7 pages/s and retained 12.7 MiB.

On [388 mixed pages](../reader_throughput/peer_go/results69.json), Spider returned Markdown and Go returned plain text. [Go scored](../reader_throughput/go62.json) 0.8680 word F1 and 0.8513 four-token F1. Spider processed 736.0 pages/s against 58.8 for Go. **Go retained less memory with default settings**, 21.5 MiB against 28.2 MiB for Spider. The native comparison excludes both Python clients.

On [a separate run](../reader_throughput/peer_go/trim69.json) with [optional glibc thresholds](../../docs/query.md#reduce-worker-memory-on-linux) for Spider, it retained 10.2 MiB and processed 609.8 pages/s. Go retained 22.2 MiB and processed 64.1 pages/s. These runs took place at different times on a shared host. They cannot isolate the effect of the thresholds.

## Verify the results

From the repository root, use Python 3.12 to check the reports without downloading the datasets. These commands recompute scores and check the recorded passes. They cannot reproduce elapsed times without the workers and inputs.

```sh
a=benchmarks/reader_throughput
r=benchmarks/regions
c=benchmarks/wcxb/readers64
g=benchmarks/wcxb/guides65
python3 -IBS "$c/compare.py" --verify "$c/results69.json"
python3 -IBS "$g/go_peer.py" --reference "$c/results69.json" --verify "$g/go69.json"
python3 -IBS "$a/mixed.py" --pair 68-69 --verify "$a/mixed69.json"
python3 -IBS "$a/paired.py" --mixed "$a/mixed69.json" --pair 68-69 --verify "$a/paired69.json"
python3 -IBS "$a/paired.py" --mixed "$a/mixed69.json" --pair 68-69 --verify "$a/paired69-repeat.json"
python3 -IBS "$r/development.py" --focus --verify "$r/focus69.json"
python3 -IBS "$r/compare_development.py" "$r/focus68.json" "$r/focus69.json"
python3 -IBS "$r/efficiency.py" --focus --reference "$r/focus69.json" --verify "$r/efficiency69.json"
python3 -IBS "$a/protocol.py" --all-known --prose --verify "$a/all69.json"
python3 -IBS "$r/compare_readers.py" "$a/all69.json" "$r/focus69.json"
python3 -IBS "$a/footprint.py" --report "$a/all69.json" --verify "$a/retained69.json"
python3 -IBS "$a/peer_go/compare.py" --reference "$a/all69.json" --verify "$a/peer_go/results69.json"
python3 -IBS "$a/peer_go/compare.py" --trim --reference "$a/all69.json" --verify "$a/peer_go/trim69.json"
python3 -IBS "$g/test_article69.py"
python3 -IBS "$g/test_article69_intervals.py"
python3 -IBS "$g/article69.py" --verify "$g/article69.json"
python3 -IBS "$g/article69_intervals.py" --reference "$g/article69.json" --verify "$g/article69-intervals.json"
sites=benchmarks/wcxb/mixed_sites
python3 -IBS "$sites/test_focus69.py"
python3 -IBS "$sites/focus69.py" --verify "$sites/focus69.json"
```

## Run the WCXB comparisons again

Use the licensed WCXB checkout and pinned Python environment from the [article study](../wcxb/guides65/STREAMS.md) and [mixed-page study](../wcxb/mixed_sites/). Keep the saved pages outside the repository. Set `py` to the Python interpreter, `wcxb` to the local checkout, and `before` to the exact 0.68 binary recorded in [the mixed report](../wcxb/mixed_sites/focus69.json). Use the [0.68 release candidate](https://github.com/mstuart/blood-spider/tree/090be66fde02c27f555789fe21aafa01c87276c2) as the baseline. The later stream experiment also reports 0.68 but has a different digest.

After building 0.69, choose a logical CPU available to you on Linux. The commands write new reports to a temporary directory.

```sh
out=$(mktemp -d)
cpu=0
g=benchmarks/wcxb/guides65
sites=benchmarks/wcxb/mixed_sites
taskset -c "$cpu" "$py" -B "$g/article69.py" --spider ./spider --wcxb "$wcxb" --measure "$out/articles.json"
python3 -IBS "$g/article69_intervals.py" --reference "$out/articles.json" --write "$out/intervals.json"
taskset -c "$cpu" "$py" -B "$sites/focus69.py" --before "$before" --after ./spider --wcxb "$wcxb" --measure "$out/mixed.json"
```

For WebMainBench, use [the local setup](READERS.md#run-the-comparison-again) with Spider 0.69 and [replay both readers](PROSE.md#check-every-mixed-page-against-both-readers) using `focus69.json`. To reproduce the serial run, add `--serial` to the `replay_peer.py` command. Use [the Go worker](../reader_throughput/peer_go/) for the native comparison.
