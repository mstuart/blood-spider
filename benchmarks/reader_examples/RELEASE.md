# Which article checks changed?

The [experimental reader](README.md) removed one unwanted passage from each of two pages in the [multilingual snippet collection](../snippets/). Both pages still contained all three required passages. Each story lost 68 whitespace-separated words. One change removed a block in the middle of the result. The other removed a final block.

We reran the [previous executable](../regions/READERS70.md) and the experimental executable on the same 1,333 saved pages. Both use the version string `spider 0.70.0`. The [new snapshot](release.json) keeps the same statuses as the [earlier one](../reader-0.15.0.json). These inputs have prior results and include development pages. No sample is a new independent test.

| Collection | Pages | Earlier F1 | New F1 | Empty | Errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Scrapinghub articles](../articles/) | 181 | 0.97875 | 0.97875 | 0 | 0 |
| [Trafilatura snippets](../snippets/) | 1,018 | 0.93397 | 0.93427 | 5 | 0 |
| [Readability pages](../readability/) | 134 | 0.93929 | 0.93929 | 4 | 0 |

Compare rows **within each collection**. Each study uses its own reference and scoring rules. The snippet score counts required and unwanted passages. It cannot tell whether every word in the story is correct. For word and four-token F1, use the [WCXB and WebMainBench comparisons](README.md#did-the-new-layout-change-results-on-larger-samples).

## Where did each reader do better?

We ran the [same 1,018 inputs](passages.json) through Spider and Trafilatura 2.4.0. Spider returned fewer unwanted passages (272 vs. 349). Trafilatura kept two more required passages (2,852 vs. 2,850) and returned text on all 1,018 pages. Spider returned 1,013. Neither reader reported an error.

Spider scored **0.93427** and Trafilatura scored **0.92298**. The difference was +0.01130. A paired 95% interval ran from +0.00231 to +0.02028. The [scorer](../snippets/run.py) resamples pages in pairs 10,000 times and pools all passage counts within each draw. Pages from the same publisher can appear together or separately. Prior development on these examples and an uneven language mix limit what this tells us about other pages.

German pages make up 689 of the 1,018 examples. Trafilatura led on the 29 French pages. The two English scores differed by less than 0.0002. The larger differences for Japanese and Chinese come from just 12 and 10 pages. The original scorer groups languages with fewer than ten examples under “Other.”

| Language | Pages | Spider passage F1 | Trafilatura passage F1 | Spider empty |
| --- | ---: | ---: | ---: | ---: |
| German | 689 | 0.94180 | 0.93749 | 4 |
| English | 170 | 0.92323 | 0.92308 | 0 |
| Spanish | 48 | 0.92977 | 0.89172 | 0 |
| French | 29 | 0.88889 | 0.89017 | 0 |
| Polish | 22 | 0.90370 | 0.90000 | 0 |
| Japanese | 12 | 0.95652 | 0.70423 | 0 |
| Chinese | 10 | 0.90000 | 0.77193 | 0 |
| Other | 38 | 0.90583 | 0.84746 | 1 |

## What if I start a new CLI process for each page?

We also ran Spider and Trafilatura on 181 Scrapinghub articles. Each pass had to reproduce both readers' [scored text and failure records](../quality/). Spider scored 0.97875 and Trafilatura 0.95974. Both returned text on every page with zero errors.

Here the Python harness read local files and started a **new Spider CLI for every page**. It kept one warm Trafilatura interpreter. Spider took a median **983 ms** to process the 181 files (184.1 pages/s). Trafilatura took **3,787 ms** (47.8 pages/s). Spider finished faster in all [six timed passes](timed.json) after warmup. Each reader saw the same file order per pass on one Linux CPU. This test measures an integration choice. For persistent workers, [use the batch comparison](README.md#how-fast-were-the-readers).

## Verify the records offline

From the checkout root with Python 3.12, run the following commands. They use counts, statuses and digests from the repository.

```sh
python3 -IBS benchmarks/reader_examples/test_release.py
python3 -IBS benchmarks/reader_examples/passages.py
python3 -IBS benchmarks/figures/run.py --verify
```

To rerun the readers, use the [local corpus instructions and replay command](../quality/#repeat-the-timing-with-spider-09). Supply the new executable for the default snapshot. For the older executable, pass `--snapshot 0.70` to `replay_reader.py`. The timing command requires a full reviewed report with the matching binary digest. A report printed with `--candidate` cannot serve as that check.

To repeat the paired snippet measurement, use the same pinned Python environment and set `SNIPPETS` to your local Trafilatura repository. Run offline.

```sh
python -IB benchmarks/reader_examples/passages.py --spider ./spider --snippets "$SNIPPETS"
```

The saved digest covers the two measured readers, all ordered per-page output hashes, counts and statuses. A different executable changes the digest even when the scores match. The offline check rebuilds that evidence using the earlier counts and the reviewed changes. The [480-page WCXB check](../figures/) also keeps its earlier snapshot available.
