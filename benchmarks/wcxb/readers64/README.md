# Choosing a reader for saved articles in Spider 0.64

On **150 known articles from 143 domains**, `article --text` had the highest word F1 among the Spider readers. Trafilatura scored highest overall. The paired interval for the difference between those two readers includes zero. Use this comparison to check behavior on these historical pages. It cannot establish a ranking on new domains or measure rejection of non-articles.

| Reader | Mean word F1 | Word precision | Word recall | Four-token F1 | Exact pages | Empty pages |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Article | 0.9553 | 0.9600 | 0.9667 | 0.9557 | 34 | 1 |
| Prose | 0.9478 | 0.9577 | 0.9552 | 0.9479 | 23 | 1 |
| Markdown with experimental `--focus` | 0.9206 | 0.8994 | 0.9740 | 0.9202 | 0 | 0 |
| Trafilatura 2.4.0 | 0.9681 | 0.9679 | 0.9762 | 0.9609 | 25 | 0 |

Article and prose each abstained once. No reader returned an error. Focus retained a larger fraction of reference words than the other Spider readers but included more extra words. Its score measures text after [Markdown rendering](../../webmain/run.py), which can change whitespace and omit image labels.

## How we scored the pages

We reused the [original WCXB sample and scoring protocol](../PROTOCOL.md) without adjusting readers on these results. WCXB © 2026 [Murrough Foley](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We selected the same subset and kept the model-assisted, human-reviewed references unchanged. Additional review of difficult cases for familiar extractors can affect comparisons.

All readers received the same saved UTF-8 HTML. Each article used a fresh `article FILE --text` process. We checked its result against the article worker's text, ignoring trailing newlines. We scored plain prose, rendered focus output, and Trafilatura's `extract(html, output_format="txt", include_comments=False)` from the warm-up pass. Every later pass matched the first. All Trafilatura counts, statuses, and output hashes matched the [historical report](../results.json).

Word F1 counts repeated lowercase words and averages page scores, assigning zero to empty predictions and failures. Four-token F1 combines the mean precision and recall of case-sensitive four-token sequences. Its precision excludes empty predictions. Exact matches require identical case-sensitive token sequences.

We resampled domains with replacement 10,000 times, seed 1400, keeping the same pages for each reader. The paired 95% intervals below apply separately to each difference in mean word F1.

| Spider reader minus Trafilatura | Difference | 95% interval |
| --- | ---: | ---: |
| Article | −0.01282 | −0.03638 to +0.00531 |
| Prose | −0.02030 | −0.04373 to −0.00269 |
| Focus | −0.04753 | −0.07195 to −0.02630 |

## Warm worker measurements

| Worker | Pages/s | Median paired time ratio, Trafilatura / worker | PSS with all workers (KiB) | PSS alone (KiB) |
| --- | ---: | ---: | ---: | ---: |
| Article | 596.5 | 18.39 | 5,479 | 9,491.5 |
| Prose | 769.0 | 23.71 | 5,228 | 9,966 |
| Focus | 519.7 | 14.19 | 5,601 | 10,178 |
| Trafilatura | 34.6 | 1.00 | 37,169.5 | 36,265 |

Each Linux worker processed all 150 pages once to warm up, then four times in matching shuffled orders. Each reader ran first once. The controller sent one pre-encoded JSON string at a time and measured wall time from write through reply. Throughput divides 150 by the median pass duration. The ratio takes the median of four paired durations. These measurements include the article worker's metadata and the Python worker's JSON handling. They exclude startup, scoring, and focus's Markdown-to-text conversion.

Retained proportional set size (PSS) is the median of four end-of-pass readings from `/proc/PID/smaps_rollup`. During timing, all four workers stayed resident. Linux apportions shared pages across processes, including the three Spider workers sharing an executable.

For the last column we repeated the warm-up and four passes with one benchmark worker resident at a time. We checked every output hash and status against the original pass. Use this column to estimate memory for a single worker. Neither column measures peak usage. Timings and memory readings depend on the host and concurrent load.

## Verify or rerun

From the repository root, verify the [report](results.json) and run synthetic checks with Python 3.12. Verification recomputes scores, intervals, and performance summaries from counts and pass measurements. It needs no article files or third-party packages.

```sh
dir=benchmarks/wcxb/readers64
python3 -I -B "$dir/compare.py" --verify "$dir/results.json"
python3 -I -B "$dir/test_compare.py"
```

To repeat the measurement on Linux, [fetch the pinned WCXB repository](../README.md#replay-a-release-binary) into `$work/wcxb`. Use CPython 3.12.14 and a trusted Spider 0.64.0 executable at `./spider`. Keep `dir` from the preceding step.

```sh
python3.12 -m venv "$work/env"
py="$work/env/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt markdown-it-py==4.0.0 mdurl==0.1.2
"$py" -I -B "$dir/compare.py" --measure "$work/readers.json" --wcxb "$work/wcxb" --spider ./spider
"$py" -I -B "$dir/compare.py" --verify "$work/readers.json"
```

Once the dependencies and Git objects are available locally, the measurement runs offline. You can use another executable version and a new output path to check for regressions. The report records executable identity, counts, statuses, and hashes. It omits HTML, reference text, and predictions. Worker timeouts or inconsistent replies invalidate the run.
