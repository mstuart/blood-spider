# Compare article readers on multilingual pages

We ran two native builds, the [optional Python reader](../../docs/documents.md) and Trafilatura 2.4.0 on the [same saved pages](../snippets/). Spider and Trafilatura have both used these pages during development. Use these results to check regressions on known examples. They cannot establish performance on unfamiliar sites.

## Passage scores

Both native builds returned the same text and statuses on all 1,018 pages. Their aggregate text hash and page-level counts also matched the [previous quality run](../quality/results.json). Trafilatura reproduced its previous results. The native reader had the highest pooled F1. The optional reader adds passage-level evidence but missed 99 more wanted snippets than either native build and kept 87 more unwanted snippets.

| Reader | F1 | Precision | Recall | Missed | Extra | Empty |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.11.0 | 0.9331 | 0.9122 | 0.9550 | 134 | 274 | 6 |
| Spider 0.12.0 development build | 0.9331 | 0.9122 | 0.9550 | 134 | 274 | 6 |
| Optional Python article reader | 0.9024 | 0.8838 | 0.9218 | 233 | 361 | 25 |
| Trafilatura 2.4.0 | 0.9230 | 0.8910 | 0.9574 | 127 | 349 | 0 |

Each native reader abstained five times and returned exit code 2 at zero-based page index 267. The optional reader abstained on 24 pages and rejected embedded NUL characters at index 771. Trafilatura returned text for every page.

The corpus contains 1,018 pages in 28 languages. German contributes 689 pages. The evaluator checks 2,979 snippets to keep and 2,810 snippets to exclude. It removes control characters from predictions, applies Unicode NFC, collapses whitespace and checks case-sensitive substrings. Each label counts once per page. The F1 score pools the counts over the selected pages. An extraction error or abstention counts as an empty prediction. Missing labels mean some extra text escapes penalties. The score also ignores ordering, duplication, metadata and the quality of provenance.

## What changed

We used the [existing hostname split](../snippets/README.md#how-we-separated-development-pages) to review 388 pages while adjusting the optional reader. The initial implementation scored 0.8378 passage F1 on these development pages. It often discarded subheadings and short paragraphs and sometimes suppressed whole stories because a taxonomy class resembled a page control. The revised reader scores regions by substantive prose, keeps supporting text within the selected region and filters trailing headings and common page controls. It skips pronunciation glosses in Japanese ruby markup. The [local regression script](../../scripts/documents.py) checks these behaviors using separate examples.

We froze the revised Python code before scoring the other 630 pages in this run. Earlier Spider releases used all 1,018 pages. The development measurement for the initial, unpublished Python draft is a diagnostic. The reproducible comparison covers the final Python implementation and the three other readers.

| Pages | Native 0.11 and 0.12 F1 | Optional Python F1 | Trafilatura F1 |
| --- | ---: | ---: | ---: |
| Development (388) | 0.9329 | 0.9091 | 0.9252 |
| Remaining (630) | 0.9332 | 0.8983 | 0.9216 |

The native reader outscored the optional reader in each language group. The two smallest individual groups have just 10 and 12 pages. A few labels can substantially change their scores. Following the original scorer, the last row pools languages with fewer than 10 pages each.

| Language | Pages | Native F1 | Optional Python F1 | Trafilatura F1 |
| --- | ---: | ---: | ---: | ---: |
| German | 689 | 0.9408 | 0.9148 | 0.9375 |
| English | 170 | 0.9202 | 0.9004 | 0.9231 |
| Spanish | 48 | 0.9298 | 0.8746 | 0.8917 |
| French | 29 | 0.8889 | 0.8395 | 0.8902 |
| Polish | 22 | 0.9037 | 0.8714 | 0.9000 |
| Japanese | 12 | 0.9565 | 0.9167 | 0.7042 |
| Chinese | 10 | 0.9000 | 0.7931 | 0.7719 |
| Other | 38 | 0.9058 | 0.8037 | 0.8475 |

## Reproduce the run

Use a checkout of Blood Spider and both trusted native executables. Replace the paths below. The corpus is the Trafilatura Git repository containing commit `e61339457c096b7efb090dc22ea6fd543a73b4e6`. The [corpus setup](../snippets/README.md#run-both-readers) shows how to fetch that revision. Run from the project root with Python 3.12.

```sh
work=$(mktemp -d)
python3.12 -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install --only-binary=:all: -r benchmarks/articles/requirements.txt -r spider_extract/requirements.txt
"$py" -I -B benchmarks/field/multilingual.py \
  --corpus /path/to/trafilatura --baseline /path/to/spider-0.11.0 \
  --spider ./spider --output "$work/languages.json"
python3 -I -B benchmarks/field/multilingual.py --verify "$work/languages.json"
```

The runner reads pinned Git blobs, verifies the input manifest and uses Trafilatura's decoder for all four readers. It transcodes 28 pages. It records reader identities, aggregate output hashes, pooled scores, per-language scores and page-level counts in sorted URL order. Each count row holds true positives, false positives, false negatives and true negatives. The standard-library verifier checks the corpus identifiers, split, per-page label totals, statuses and derived scores. Rerun the readers to verify output hashes.

## Interpret the timings

The accumulated reader calls over 1,018 pages took 3.571 seconds for Spider 0.11, 3.800 seconds for the 0.12 development build, 7.043 seconds for the optional Python reader and 27.494 seconds for Trafilatura. These are one-pass wall times with decoding, fixture setup and scoring excluded.

The runner rotates the call order on each page. Each native call starts a fresh `article input.html --text` process with a 30-second timeout. The Python reader runs in-process on the same file and includes metadata and JSON serialization. This omits supervisor startup and process limits, so use the CLI when parsing untrusted documents. Trafilatura receives the same decoded HTML string in-process with tables and fallback enabled, formatting and comments disabled. A single pass on a shared machine, with different startup and I/O costs, cannot support a general speed comparison.
