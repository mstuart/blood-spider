# Evaluate Spider on reserved WCXB domains

Spider 0.16.0 and 0.15.0 returned identical text hashes and statuses on **330 articles from 320 domains**. Trafilatura had higher mean word F1. Spider matched more complete token sequences and included fewer unwanted snippets.

| Reader | Mean word F1 | Precision | Recall | Four-token F1 | Exact pages | Abstentions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.16.0 | 0.9225 | 0.9159 | 0.9441 | 0.9327 | 66 | 10 |
| Spider 0.15.0 | 0.9225 | 0.9159 | 0.9441 | 0.9327 | 66 | 10 |
| Trafilatura 2.4.0 | 0.9413 | 0.9427 | 0.9599 | 0.9379 | 50 | 0 |

The 95% paired bootstrap interval for Spider 0.16.0 minus Trafilatura was −0.03746 to −0.00218, with an observed difference of −0.01875. Neither Spider build encountered an execution error. Trafilatura returned text on every page. Both Spider builds found 84.10% of required snippets and 3.00% of unwanted snippets, compared with Trafilatura's 85.60% and 4.07%. These are page averages over 1,462 required and 1,276 unwanted snippets.

**Ten missed articles on ten domains account for the mean F1 gap.** Trafilatura's word F1 on those ten pages summed to 7.26 points. The difference over all 330 pages summed to 6.19 points in its favor. Among the 320 pages where both readers returned text, Spider averaged 0.9513 and Trafilatura averaged 0.9480. This last comparison depends on Spider's own selection, so use the full sample to compare readers. Article-only labels cannot measure false positives on other page types.

This comparison uses a new Spider split of Murrough Foley's [Web Content eXtraction Benchmark](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9). It uses the upstream **development** data. Spider had already checked these records mechanically for overlap when preparing the [earlier WCXB comparison](../wcxb/README.md). Other extractors may have used public development pages. The results describe this split and cannot establish a ranking on new sites.

The [original protocol](../wcxb/PROTOCOL.md) describes WCXB's model-assisted, human-reviewed annotations, limitations and licensing. We selected a subset and computed hashes and aggregate counts under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). No article HTML or reference text appears in this directory.

## How the split works

The [preselection](preselection.json) uses only the repository tree and metadata. Of the 1,497 development records, 139 share a numeric filename with a test record. The upstream metadata uses one key per number, so we reject every ambiguous development key. Of the remaining 711 article entries, 670 on 650 registrable domains lie outside the entire 511-page test set according to the index.

The [audit](select_domains.py) checks these 670 against one another, the other 827 development records, all 511 test records including the 150 scored earlier, and 1,833 older pages. Those pages include 181 Scrapinghub articles, 1,018 Trafilatura fixtures, 134 Readeck cases and all 500 Dragnet entries. The audit checks HTML and normalized reference hashes, normalized URLs including canonical and Open Graph addresses, and shared phrases in references and visible text. It uses the same 12-word threshold and Courlan 1.5.0 domain grouping as the original protocol. An ambiguous domain, empty label, type mismatch or overlap removes the entire candidate domain. This can miss changed articles and templates shared across domains.

The audit excluded 45 candidates. The comparison uses **330 articles on 320 domains**. Another 295 articles on 291 separate domains remain in reserve.

We fixed the assignment rule before checking the content. Hash the lowercase hexadecimal domain SHA-256 prefixed with `blood-spider:1700:`. Use the whole domain when the new digest begins with 0 through 7. Reserve the rest for later. The [manifest](manifest.json) contains the evaluation rows and only a combined hash and counts for the eligible reserve. The runner reads only selected development IDs.

## Reproduce the selection

Run from the repository root with Python 3.12 and Git. Follow the [source setup](../wcxb/PROTOCOL.md#reproduce-the-eligibility-check) to set `work`, `py`, `articles`, `snippets`, `readability` and `dragnet`. Keep the pinned WCXB repository at `$work/wcxb`.

```sh
"$py" -I -B benchmarks/reserved/preselect.py "$work/wcxb" "$work/pool.json"
cmp benchmarks/reserved/preselection.json "$work/pool.json"
"$py" -I -B benchmarks/reserved/select_domains.py --benchmarks benchmarks \
  --wcxb "$work/wcxb" --articles "$articles" --snippets "$snippets" \
  --readability "$readability" --dragnet "$dragnet" --output "$work/reserved.json"
cmp benchmarks/reserved/manifest.json "$work/reserved.json"
python3 -I -B benchmarks/reserved/run.py --wcxb "$work/wcxb" --check-inputs
```

## Compare three readers

Use trusted binaries for Spider 0.16.0 and 0.15.0. The runner checks the installed versions in [requirements.txt](../articles/requirements.txt). It starts a new process for each native `article FILE --text` call with a 30-second timeout. Trafilatura 2.4.0 runs in memory with comments disabled. Each receives the same UTF-8 input. All errors and abstentions stay in the denominator as empty predictions.

```sh
"$py" -I -B benchmarks/reserved/run.py --measure --wcxb "$work/wcxb" \
  --candidate ./spider --previous ./spider-0.15.0 --output "$work/comparison.json"
python3 -I -B benchmarks/reserved/run.py --verify --output "$work/comparison.json"
```

Use `--frozen` to require the original binary hashes. The runner writes to a new file. The verifier recomputes the results from the recorded rows and validates status consistency, dimensions and reference counts. Only replay can check the actual outputs.

The primary metric averages WCXB's lowercase word F1 over all pages. It counts duplicate words and ignores word order. The secondary four-token score omits empty predictions from mean precision. Exact matches require identical case-sensitive token sequences. Snippet rates average each page's fraction of matching strings. Confidence intervals use 10,000 paired bootstrap samples of whole domains with replacement, seed 1700, using the 2.5th and 97.5th percentiles of the mean word F1 differences.

## Check the saved comparison without the earlier corpora

The offline verifier uses Python 3.12 and the standard library. Run it from the repository root.

```sh
python3 -I -B benchmarks/reserved/run.py --verify
```

The report's `ids` define the page order for each reader. The `columns` array defines each row's counts, status and output SHA-256. The verifier checks the archived report, both selection files, versions, executable identities, reader statuses, reference sizes and score calculations. To check another build, use the [pinned WCXB repository](../wcxb/README.md#replay-a-release-binary) and a trusted executable. No other corpora or Python packages are required.

```sh
python3 -I -B benchmarks/reserved/run.py --replay ./spider --wcxb "$work/wcxb"
```

The replay compares every output hash, status and count with the archived 0.16.0 results. It returns a failure with the differing IDs if any row changes.
