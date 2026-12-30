# Article extraction benchmark

The [first Spider 0.5.0 reader](https://github.com/mstuart/blood-spider/tree/e58e34ca8a6d3436086d06b4771c5ba8573fc39c) scored **0.9571 F1** on 116 held-out pages. It returned text for 114 pages, matched the reference tokens exactly on 40, and abstained on two. Spider 0.4.0's whole-page Markdown scored 0.4700 F1. Trafilatura 2.4.0 scored 0.9591 F1, with higher recall and lower precision than Spider. All three ran without errors.

Only the first pass was blind. We reviewed errors on those pages before revising the reader. The same 116 IDs remain in the `test` split for comparison. They no longer provide an independent estimate for the revised reader.

## First-pass article body quality

The first five numeric columns cover the 116 test pages. The last two include pages used during development. The comparison measures article body text only. It doesn't test metadata, network fetching, JavaScript rendering, or whether a reader correctly rejects pages that contain no article.

| Reader | Test F1 | Precision | Recall | Exact | Empty | Dev F1 (65) | All F1 (181) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.5.0 article | 0.9571 | 0.9514 | 0.9628 | 40 | 2 | 0.9788 | 0.9649 |
| Spider 0.4.0 Markdown | 0.4700 | 0.3101 | 0.9709 | 0 | 0 | 0.4857 | 0.4757 |
| Trafilatura 2.4.0 | 0.9591 | 0.9368 | 0.9824 | 32 | 0 | 0.9608 | 0.9597 |
| rs_trafilatura 9261e08, archived | 0.9691 | 0.9474 | 0.9919 | 34 | 0 | 0.9714 | 0.9700 |
| AutoExtract, archived in 2019 | 0.9686 | 0.9839 | 0.9537 | 53 | 0 | 0.9726 | 0.9700 |
| Trafilatura 2.0.0, archived | 0.9579 | 0.9354 | 0.9815 | 31 | 0 | 0.9567 | 0.9575 |
| Diffbot, archived in 2019 | 0.9524 | 0.9610 | 0.9439 | 39 | 1 | 0.9484 | 0.9509 |
| Readability.js 0.6.0, archived | 0.9424 | 0.9052 | 0.9828 | 17 | 0 | 0.9543 | 0.9467 |

### Uncertainty in the F1 differences

The table gives Spider's test F1 minus each comparator. Positive values favor Spider. We chose rs_trafilatura because it had the highest published full-corpus F1 among the open-source archives.

| Comparator | F1 difference | 95% paired bootstrap interval |
| --- | ---: | ---: |
| Spider 0.4.0 Markdown | +0.4870 | +0.4419 to +0.5328 |
| Trafilatura 2.4.0 | −0.0020 | −0.0225 to +0.0160 |
| rs_trafilatura, archived | −0.0121 | −0.0372 to +0.0078 |

The runner draws 116 test IDs with replacement 10,000 times using seed 500. Each draw uses the same IDs for all readers and recomputes F1. The interval spans the 2.5th and 97.5th percentiles of the differences. Both Trafilatura intervals include zero, so this sample doesn't establish which reader has higher F1. The intervals treat pages as independent and don't account for shared site templates.

## First-pass throughput on saved HTML

Spider processed 7.21 times as many pages per second as Trafilatura on this host. The [timing runner](throughput.py) measured each reader's complete call path over 181 local files totaling 31,459,508 uncompressed bytes.

| Reader | Median pass (ms) | Range (ms) | Pages per second |
| --- | ---: | ---: | ---: |
| Spider 0.5.0, fresh CLI per file | 627.529 | 505.200 to 958.937 | 288.433 |
| Trafilatura 2.4.0, warm Python process | 4,527.058 | 3,903.071 to 4,703.207 | 39.982 |

Both readers process one file at a time, including file I/O and UTF-8 decoding. Spider's time includes process startup, stdout capture, and exit. Python calls Trafilatura in the same interpreter throughout, excluding imports. The results depend on these interfaces, filesystem caching, and host load. We used CPython 3.12.14 on a shared Linux x86-64 host with an AMD EPYC 9V74.

The runner decompresses the files before timing. It discards one warmup pass, then alternates which reader goes first over six measured passes. Both readers see the same shuffled page order within a pass. After each pass, including warmup, the runner checks each reader's exit statuses and SHA-256 digest of its complete output against the quality run. The [raw timings](throughput.json) retain all seven passes.

## After reviewing the errors

An intermediate revision (0.9673 F1) recovered the two articles the first pass missed. It also selected a short featured link over a 35-paragraph story on the page whose ID begins with `680c28`. The link contained the only `h1`. Matched sequences fell from 1,274 to zero. The next revision limited this override to cases where the largest article contains at least two nested articles. That change restored all 1,274 matches. [Commit 2c8cd04](https://github.com/mstuart/blood-spider/tree/2c8cd04edeb038ecdfedb8dcac21bea8295b4b94/benchmarks/articles) scored 0.9756 F1 on the original 116 test pages.

We then refined the reader using 388 development pages from the [multilingual snippet benchmark](../snippets/). We split that corpus by hostname, reserving the remaining 630 pages for evaluation of those changes. The original 116 pages here remained available for regression checks.

The [revised reader](reviewed.json) returned text for all 116 pages and matched 44 exactly. It scored **0.9765 F1**, with 0.9645 precision and 0.9888 recall. Its F1 was 0.9798 on the 65 development pages and 0.9777 across all 181 pages. Compared with commit `2c8cd04`, page F1 improved on nine of the 181 pages and fell on one. The other 171 scores and all comparator outputs stayed the same. The bootstrap intervals describe variation within this reused sample and cannot account for tuning on it.

We [timed both readers again](reviewed-throughput.json) on all 181 pages. A pass took a median of 578.084 ms for the revised Spider CLI (313.103 pages/s) and 3,592.965 ms for Trafilatura (50.376 pages/s). Host load varies, so compare readers within the same run.

## How the comparison works

[Scrapinghub's benchmark](https://github.com/scrapinghub/article-extraction-benchmark/tree/4a3bc979f76c0df73cb95fe272e2fc1b96f9f010) pairs saved HTML with a reference article body. Spider used the 65 IDs starting with `0` through `5` for development. The remaining 116 IDs start with `6` through `f`. We froze the first reader before scoring those pages. The split is by page, so publishers and templates can appear in both sets. Other projects may have used these public pages for development.

Each CLI reads the same decompressed file in a new process. Spider 0.5.0 writes plain text with `article FILE --text`. Spider 0.4.0 writes whole-page Markdown with `markdown FILE`, including link destinations. This baseline measures what changed for someone using Spider to read an article. Trafilatura 2.4.0 receives the same HTML directly through `trafilatura.extract(html, include_comments=False)`. The runner replaces malformed UTF-8 with U+FFFD for all three readers. All 181 files contained valid UTF-8.

The 34 archived entries in [results.json](results.json) come from the benchmark's saved predictions. Their versions and settings vary. The [runner](run.py) scores those files directly and checks all four full-corpus metrics against the published values to three decimal places. It never runs the benchmark's scripts.

### Scoring

The [upstream evaluator](https://github.com/scrapinghub/article-extraction-benchmark/blob/4a3bc979f76c0df73cb95fe272e2fc1b96f9f010/evaluate.py) splits text into Unicode `\w+` tokens and preserves case. Each overlapping sequence of four tokens counts once per occurrence. A shorter nonempty sequence counts as one unit.

- **Precision** measures how many predicted sequences occur in the reference. The average excludes pages with no predicted tokens.
- **Recall** measures how many reference sequences the reader returned. The average excludes empty references.
- **F1** is the harmonic mean of those two page averages. A long article carries the same weight as a short one.
- **Exact** counts pages with identical token sequences. Punctuation and spacing can differ.

An empty prediction earns zero recall on a nonempty reference. The runner retains abstentions (Spider exit 1 with empty output) and errors as empty predictions. It records the reason by page ID, including a 30-second CLI timeout, an unexpected exit, invalid output encoding, or a Trafilatura exception. Each saved row gives matched, extra, and missing sequence counts and an exact-match flag, in the order of `ids`. The saved results contain no article text or HTML.

## Reproduce the comparison

Run from the repository root with Python 3.12 and Git. To verify the saved page IDs, scores, and intervals offline, use the standard library alone.

```sh
python3 benchmarks/articles/run.py --verify
python3 benchmarks/articles/throughput.py --verify
python3 benchmarks/articles/run.py --verify --reviewed
python3 benchmarks/articles/throughput.py --verify --reviewed
```

To rerun the development set, put Spider 0.5.0 at `./spider` and get the pinned corpus in a temporary directory.

```sh
work=$(mktemp -d)
git clone https://github.com/scrapinghub/article-extraction-benchmark.git "$work/corpus"
git -C "$work/corpus" checkout --detach 4a3bc979f76c0df73cb95fe272e2fc1b96f9f010
python3 benchmarks/articles/run.py "$work/corpus" --spider ./spider
```

Add `--diagnostics "$work/differences.txt"` to inspect the worst development pages first. The file contains missing and extra token excerpts. Keep it local. The runner rejects this option with `--full`.

To rerun the first pass, build Spider at [commit e58e34c](https://github.com/mstuart/blood-spider/tree/e58e34ca8a6d3436086d06b4771c5ba8573fc39c) and put its executable at `./spider-first`. Extract the [Spider 0.4.0 release](https://github.com/mstuart/blood-spider/releases/tag/v0.4.0) executable as `./spider-0.4.0`. Use the same shell and install [the pinned Python dependencies](requirements.txt) in an isolated environment.

```sh
python3 -m venv "$work/venv"
"$work/venv/bin/python" -m pip install -r benchmarks/articles/requirements.txt
"$work/venv/bin/python" benchmarks/articles/run.py "$work/corpus" --full \
  --spider ./spider-first --baseline ./spider-0.4.0 --trafilatura --output "$work/results.json"
```

The runner prints test scores and writes all three splits to `$work/results.json`. Compare the `rows` and `scores` fields when using different builds. Executable hashes can differ.

Use that file to check the timed readers against the outputs you just scored.

```sh
"$work/venv/bin/python" benchmarks/articles/throughput.py "$work/corpus" \
  --spider ./spider-first --quality "$work/results.json" --output "$work/throughput.json"
```

Use the revised executable at `./spider` and the same corpus and Python environment to reproduce the post-review measurements.

```sh
"$work/venv/bin/python" benchmarks/articles/run.py "$work/corpus" --full --reviewed \
  --spider ./spider --baseline ./spider-0.4.0 --trafilatura --output "$work/reviewed.json"
"$work/venv/bin/python" benchmarks/articles/throughput.py "$work/corpus" --reviewed \
  --spider ./spider --quality "$work/reviewed.json" --output "$work/reviewed-throughput.json"
```

If you only need the Spider and archive scores, omit `--trafilatura` and skip the Python dependencies and timing run. The archive still includes Trafilatura 2.0.0.
