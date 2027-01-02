# Which saved articles should you review first?

If you can inspect 15 of 150 articles, start with pages where `article` and `prose` return very different word counts. In the [extended reader trial](../wcxb/boundaries/), those 15 pages accounted for **68.4% of the article reader's total word F1 shortfall**. Reviewing the 15 shortest article outputs covered 34.1%. These figures describe previously studied pages.

Compare both results with the saved HTML before changing an extraction. On the first 15 pages, `article` scored higher than `prose` on word F1 nine times and lower six times.

## How the queue chooses files

[Try the queue on three saved pages](../../examples/README.md#choose-articles-to-review). The [Python example](../../examples/review_articles.py) checks every input and prints up to `--budget` records. It leaves both answers unchanged.

1. Put `error` first, followed by `both_empty` when neither reader finds a word. Both statuses have a null `gap`.
2. For other pages, divide the absolute difference in word counts by the larger count. A single empty reader gives a gap of 1.
3. Take the largest gaps first. Ties keep input order. Equal lengths can hide different text.

If the budget leaves out errors or empty results, stderr reports how many. Increase the budget to inspect them.

## How much time does worker reuse save?

On the 24 HTML examples in this checkout, the median time to choose eight files fell from **229 ms to 117 ms** with `--persistent`. Both commands printed the same eight records, warned about three more incomplete files and exited with code `1`. In a [second run](queue-guides.json) on the [guide reader](GUIDES.md), the same commands took **188 ms and 114 ms**. The 24 input hashes, output hash, warning and exit status matched the first run. The persistent command keeps two workers alive during the run. We didn’t measure the change in memory for this command.

[Reproduce the comparison](review_timing.py) from the repository root with Python 3.10 or later.

```sh
python3 -IBS benchmarks/reader_examples/review_timing.py ./spider
```

The [first run](queue.json) used Python 3.12.14 and one Linux x86-64 CPU with the [experimental reader](https://github.com/mstuart/blood-spider/commit/787b9e3ae37e333a69527fafdce22411045e5268). The script alternates the order of the two commands for eight timed pairs after one warmup pair. Timing includes Python startup, local file reads, ranking and worker shutdown. Larger HTML files may spend a smaller share of the time starting workers.

## What did the first 15 pages contain?

The [Web Content Extraction Benchmark (WCXB) subset](../wcxb/PROTOCOL.md) covers 150 articles from 143 domains. The queue uses only reader statuses and output lengths. The [scorer](../wcxb/run.py) counts repeated lowercase Unicode words with Python's `\w+`, just like the local example. Adding matched and extra words recovers each output length. The final newline in the archived article output leaves that count unchanged.

F1 balances missing and extra content. For each page, subtract the article reader's F1 from 1 to measure its shortfall. A perfect answer contributes zero and an empty answer contributes one. The share below divides the sum for the first 15 pages by the sum for all 150. The last two columns count individual words across pages, so a long article can contribute many missing words.

| Review order | Word shortfall | Four-token shortfall | Missed words | Extra words |
| --- | ---: | ---: | ---: | ---: |
| Largest gaps, first 15 | 68.41% | 61.25% | 10,053 | 2,969 |
| Shortest articles, first 15 | 34.11% | 30.15% | 4,385 | 217 |
| All 150 | 100% | 100% | 13,837 | 8,094 |

Each Spider text reader abstained once, on different pages. Both pages appeared in the first 15. Among the 148 pages where both returned words, the 13 remaining selections accounted for 62.85% of the word shortfall. No reader reported an error.

## How did the other readers score?

We scored each reader on the same 15 pages. Each pair shows mean **word F1 / four-token F1**, giving each page one vote. Word F1 ignores order. The [four-token scorer](../articles/run.py) compares consecutive sequences with case preserved. We average the individual page scores for both measures, including zeros for empty results and errors. The original reader reports also combine average precision and recall for a separate four-token score.

| Reader | First 15 | Other 135 | All 150 | Empty |
| --- | ---: | ---: | ---: | ---: |
| Article | 0.6941 / 0.6726 | 0.9843 / 0.9770 | 0.9553 / 0.9466 | 1 |
| Prose | 0.6457 / 0.6287 | 0.9814 / 0.9719 | 0.9478 / 0.9376 | 1 |
| Focused Markdown as text | 0.7632 / 0.7378 | 0.9387 / 0.9282 | 0.9211 / 0.9092 | 0 |
| Go Readability 2.1.3 | 0.8351 / 0.8189 | 0.9676 / 0.9607 | 0.9544 / 0.9465 | 0 |
| Trafilatura 2.4.0 | 0.8612 / 0.8306 | 0.9800 / 0.9716 | 0.9681 / 0.9575 | 0 |

Over all 150 pages, the paired 95% intervals for the difference in mean word F1 include zero. For article minus [Go Readability](../wcxb/boundaries/go.json), the interval runs from −0.0207 to +0.0196. For article minus [Trafilatura](../wcxb/boundaries/replay.json), it runs from −0.0364 to +0.0053. The order of those readers remains uncertain.

## How much could the review order help on other sites?

To check how sensitive the result was to the mix of sites, we resampled 143 domains with replacement 10,000 times using seed 1400. We kept all pages of each sampled domain, including repetitions, and ranked each sample both ways with 15 slots. The middle 95% of results covered **39.3% to 81.0%** of the article word shortfall for the queue. Its advantage over reviewing the shortest articles first ranged from 2.9 to 58.4 percentage points.

Selecting the first 15 pages by disagreement between Spider readers can favor other readers on those pages. This retrospective analysis uses an illustrative 10% budget. Tuning a rule, budget, or reader on these pages can inflate its apparent performance. Resampling leaves that bias in place. Before relying on a ranking, fix your budget and rule, then test on new sites. Include some lower-ranked pages in your checks to see what the queue misses.

## Verify the archived counts

From the repository root with Python 3.12, run the [offline analysis](review.py). It uses the existing report verifiers and prints aggregate JSON. You need neither a WCXB checkout nor a Spider executable.

```sh
python3 -IBS benchmarks/reader_examples/review.py
```

Both executables report `spider 0.70.0`. The [build checks](../wcxb/boundaries/check.py) distinguish them by SHA-256. The tables use [trial 95d4ac4](https://github.com/mstuart/blood-spider/commit/95d4ac4097a3f500455ccee4258c5dcd3c54b02a), digest prefix `b88acec9`, from the [reader replay](../wcxb/boundaries/replay.json) and [Go comparison](../wcxb/boundaries/go.json). This trial predates the change to handle separate loading placeholders.

The [0.70 baseline](../wcxb/readers64/results70.json) and its [Go comparison](../wcxb/guides65/go70.json) use digest prefix `7c93d5d1`. Its first 15 pages covered 68.39% of the word shortfall and 61.23% of the four-token shortfall. The baseline reuses the same articles, so it adds no independent test sites.

Derived counts from [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9), © 2026 Murrough Foley, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This analysis groups the published subset by review order and recomputes the metrics.
