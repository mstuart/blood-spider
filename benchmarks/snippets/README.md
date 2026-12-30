# Multilingual article extraction

Trafilatura 2.4.0 kept 94 more wanted snippets and included 39 fewer unwanted snippets than Spider 0.5.0 on [Trafilatura's evaluation set](https://github.com/adbar/trafilatura/blob/e61339457c096b7efb090dc22ea6fd543a73b4e6/tests/README.rst). The 1,018 saved pages cover 966 hostnames and 28 languages. They include blogs, government and company sites, and news articles.

| Reader | F1 | Precision | Recall | Accuracy | Empty | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.5.0 | 0.9006 | 0.8767 | 0.9258 | 0.8948 | 32 | 2 |
| Trafilatura 2.4.0 | 0.9230 | 0.8910 | 0.9574 | 0.9178 | 0 | 0 |

Spider abstained on 30 pages. Two more pages returned `ExtractError.Limit` (exit 2). All 32 count as empty. Trafilatura returned text on every page.

Spider's F1 minus Trafilatura's was **−0.0224**. The 95% paired bootstrap interval ran from −0.0327 to −0.0122. The runner resamples 1,018 pages with replacement 10,000 times using seed 500. Each draw uses the same pages for both readers and recomputes F1 from pooled counts. The interval uses the 2.5th and 97.5th percentiles of the differences and assumes independent pages. Pages on the same site may share templates.

German pages account for about two thirds of the sample. The table follows the upstream grouping rule and pools languages with fewer than 10 pages. Scores for small groups can shift substantially on a single page.

| Language | Pages | Spider F1 | Trafilatura F1 |
| --- | ---: | ---: | ---: |
| German | 689 | 0.9062 | 0.9375 |
| English | 170 | 0.8915 | 0.9231 |
| Spanish | 48 | 0.8986 | 0.8917 |
| French | 29 | 0.8439 | 0.8902 |
| Polish | 22 | 0.8971 | 0.9000 |
| Japanese | 12 | 0.9429 | 0.7042 |
| Chinese | 10 | 0.8710 | 0.7719 |
| Other languages | 38 | 0.8796 | 0.8475 |

## What the scores mean

Each page has short passages labeled `with` (keep) and `without` (exclude). The [upstream scoring rule](https://github.com/adbar/trafilatura/blob/e61339457c096b7efb090dc22ea6fd543a73b4e6/tests/eval_common.py) checks case-sensitive substrings after filtering control characters, normalizing Unicode to NFC, and collapsing whitespace. Each label counts once per page. The benchmark pools all 2,979 positive and 2,810 negative labels before calculating scores.

Precision measures the share of matched snippets that belong in the article. Recall measures the share of positive snippets the reader found. F1 is their harmonic mean. Accuracy counts both included positives and excluded negatives as correct.

A reader can pass every check and still repeat paragraphs, reorder text, or include unrelated material that lacks a label. The [Scrapinghub benchmark](../articles/) measures overlap with full reference articles using word sequences. Its F1 uses different units and averaging.

We froze Spider after reviewing the Scrapinghub results and before running either reader on these snippets. The corpora share 13 hostnames and no exact page URLs. Trafilatura uses this corpus in its own regression tests, so only Spider had a blind test here.

## Verify the saved results

Run this command from the Spider repository root with Python 3.12. It checks the saved per-page counts against a fingerprint of the language and label totals for each page, then recomputes every score and the paired interval. This check needs no network, third-party packages, or Spider executable.

```sh
python3 -I benchmarks/snippets/run.py --verify
```

The [saved results](results.json) identify pages by their zero-based position in sorted URL order from [evaldata.json](https://github.com/adbar/trafilatura/blob/e61339457c096b7efb090dc22ea6fd543a73b4e6/tests/evaldata.json). Each row lists true positives, false positives, false negatives, and true negatives. The corresponding status records successful output, abstention, empty text, or an error. The empty count includes abstentions and errors. Any empty output misses every positive label and avoids every negative label.

## Run both readers

Start with the [release build](../../README.md#build-and-run) at `./spider`. Run these commands in the Spider repository root. Git downloads the pinned corpus into a temporary directory. The script reads committed data directly and checks the [upstream corpus fingerprint](https://github.com/adbar/trafilatura/blob/e61339457c096b7efb090dc22ea6fd543a73b4e6/tests/eval_baseline.json) before running either reader.

```sh
work=$(mktemp -d)
git init -q "$work/corpus"
git -C "$work/corpus" fetch --depth 1 https://github.com/adbar/trafilatura.git e61339457c096b7efb090dc22ea6fd543a73b4e6
python3.12 -m venv "$work/env"
"$work/env/bin/python" -m pip install -r benchmarks/articles/requirements.txt
"$work/env/bin/python" -I benchmarks/snippets/run.py "$work/corpus" --output "$work/result.json"
```

Compare the printed scores with the verification output. The JSON also records SHA-256 digests of the executable and each reader's full output. Rebuilding on another machine may change the executable digest.

The script resolves files in `tests/cache` first, then `tests/eval`, and decompresses gzip files. Spider requires UTF-8 files. To compare text extraction on the same input, the script uses the installed Trafilatura decoder for both readers. It transcodes 28 pages. All pages enter scoring, including malformed HTML. Spider runs `article input.html --text` with a 30-second timeout per process. Trafilatura runs in the same Python interpreter throughout, with fallback extraction and tables enabled, comments and formatting disabled. Neither reader receives a URL or renders JavaScript.
