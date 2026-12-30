# Multilingual article extraction

See the [four-reader comparison](readers/) for fresh runs of Mozilla Readability and Readeck Go Readability on these inputs.

## Release comparison

We checked the final reader on the same 1,018 pages after adjusting extraction on a 388-page subset. The following table shows passage F1. The [per-page results](reviewed.json) include the development indices and both readers’ counts.

| Pages | First Spider | Release Spider | Trafilatura 2.4.0 |
| --- | ---: | ---: | ---: |
| Development (388) | 0.8986 | 0.9204 | 0.9252 |
| Remaining (630) | 0.9018 | 0.9144 | 0.9216 |
| All (1,018) | 0.9006 | 0.9167 | 0.9230 |

On the 630 remaining pages, Spider’s F1 difference from the first build was +0.0126 (95% paired interval +0.0066 to +0.0189). The difference from Trafilatura was -0.0072 (95% paired interval -0.0190 to +0.0042). Each estimate uses the same paired resampling procedure described below. The release missed 113 wanted passages and kept 211 unwanted ones in that group.

## First independent test

We froze [the first multilingual build](https://github.com/mstuart/blood-spider/tree/2c8cd04) before measuring either reader. The following tables refer to that build. We then used 388 pages to develop a revision.

Trafilatura 2.4.0 kept 94 more wanted snippets and included 39 fewer unwanted snippets than the first reader on [Trafilatura's evaluation set](https://github.com/adbar/trafilatura/blob/e61339457c096b7efb090dc22ea6fd543a73b4e6/tests/README.rst). The 1,018 saved pages cover 966 hostnames and 28 languages. They include blogs, government and company sites, and news articles.

| Reader | F1 | Precision | Recall | Accuracy | Empty | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider, first run | 0.9006 | 0.8767 | 0.9258 | 0.8948 | 32 | 2 |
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

## How we separated development pages

After seeing the initial totals and checking two resource-limit errors, we selected 388 development pages by hostname. We took the first eight hexadecimal digits of the SHA-256 of the hostname as a big-endian integer, reduced it modulo five and selected residues zero and one. Pages without a hostname stay in the comparison. The script records the page indices and verifies their fingerprint.

The changes filter page controls such as menus, ratings and recommendation cards. They also allow a substantial body outside a group of article cards to take priority. We tested those changes on the 388 development pages and then froze the build before measuring the remaining 630. Only the initial test used a completely unseen dataset. We report the 630 pages separately because the initial totals were already known and the improvements used the other pages. Confidence intervals do not correct for those choices.

## Verify the saved results

Run this command from the Spider repository root with Python 3.12. It checks the saved per-page counts against a fingerprint of the language and label totals for each page, then recomputes every score and the paired interval. This check needs no network, third-party packages, or Spider executable.

```sh
python3 -I benchmarks/snippets/run.py --verify
python3 -I benchmarks/snippets/run.py --verify --reviewed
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
"$work/env/bin/python" -I benchmarks/snippets/run.py "$work/corpus" --reviewed --output "$work/result.json"
```

Compare the printed scores with the `--verify --reviewed` output. For the first run, build commit `2c8cd04`, point `--spider` at its executable and omit `--reviewed`. The JSON also records SHA-256 digests of the executable and each reader's full output. Rebuilding on another machine may change the executable digest.

The script resolves files in `tests/cache` first, then `tests/eval`, and decompresses gzip files. Spider requires UTF-8 files. To compare text extraction on the same input, the script uses the installed Trafilatura decoder for both readers. It transcodes 28 pages. All pages enter scoring, including malformed HTML. Spider runs `article input.html --text` with a 30-second timeout per process. Trafilatura runs in the same Python interpreter throughout, with fallback extraction and tables enabled, comments and formatting disabled. Neither reader receives a URL or renders JavaScript.
