# Collection extraction on WCXB

This comparison uses **90 pages on 88 domains** from the public development split of [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9). We kept those pages separate from the 72 test pages used to develop Spider's collection reader. The [protocol](PROTOCOL.md) explains the split, limitations, scoring and source license. The [manifest](manifest.json) lists the selected pages and every exclusion among unambiguous candidates.

## Results on the 90 separate pages

| Reader | Mean word F1 | Precision | Recall | No text | Exact |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.18 collection | 0.7438 | 0.6838 | 0.8924 | 1 | 1 |
| Spider 0.18 article | 0.5333 | 0.6491 | 0.5280 | 13 | 4 |
| Trafilatura 2.4.0 | 0.6410 | 0.7592 | 0.6447 | 0 | 3 |

Spider collection recovered more of the reference text. Trafilatura had higher precision and returned text on every page. Both Spider commands rejected a 2,402,440-byte page that exceeded the 2 MiB input limit. Spider article also returned no text on 12 other pages. All missing predictions score zero. Exact matches require the same case-sensitive token sequence.

We computed F1 separately for each page and averaged the results. The collection reader's lead over Trafilatura was **0.1028** with a paired 95% interval of **0.0395 to 0.1703** from 10,000 draws of whole domains. The lead over Spider article was 0.2105 (0.1357 to 0.2926). These comparisons cover linked text on the selected pages. They do not measure link destinations, field accuracy, article quality or crawl speed.

| Page type | Pages | Spider collection F1 | Spider article F1 | Trafilatura F1 |
| --- | ---: | ---: | ---: | ---: |
| Listings | 59 | 0.7682 | 0.5136 | 0.6524 |
| Collections | 31 | 0.6974 | 0.5708 | 0.6193 |

On the **72 development pages**, Spider collection scored 0.7754, Spider article 0.5035 and Trafilatura 0.7062. The collection reader's interval against Trafilatura included zero (−0.0008 to 0.1397). Keep those scores separate from the 90-page comparison.

## How the sets differ

The WCXB index identifies 98 listings and 91 collections in development after removing 139 IDs shared with the test split. We excluded 99 pages. Of the 189 candidates, 71 shared a domain with another development page type, 37 with earlier corpora and 20 with the WCXB test set. Nine lacked a usable reference. These reasons overlap. The selection used target labels, metadata, Git tree entries and earlier domain checks. It read no WCXB HTML and left the 295 reserved articles untouched.

The earlier development checks cover 39 test listings and 33 test collections on 70 domains. Two test references were missing. Treat comparisons on these 72 pages as development evidence. Both splits are public and earlier Spider data audits processed them mechanically. Other systems may have seen the pages before.

## Verify offline

Run from the repository root with Python 3.12 and the standard library.

```sh
python3 -I -B benchmarks/collections/run.py --verify
python3 -I -B benchmarks/collections/test.py
```

Verification checks the [frozen comparison](freeze.json), [report](results.json) and [file hashes](results.sha256). It validates page order, reference counts, status and output digest consistency, then recomputes the metrics and intervals from the recorded counts. The report's `columns` define each reader row. The order follows each group's `ids`. Only replay checks the executable's actual outputs. The synthetic tests check the scoring denominator, resampling of shared domains and rejection of changed counts, missing rows and misleading claims.

## Replay Spider

Use a trusted binary and the pinned data. No additional Python packages are needed for replay. Both native commands run on every page. A changed output digest, status or count causes a failure. Replay accepts a different executable hash so a local build can be compared.

```sh
work=$(mktemp -d)
git init -q --bare "$work/wcxb"
git -C "$work/wcxb" fetch --depth 1 https://github.com/Murrough-Foley/web-content-extraction-benchmark.git c039d5ee9f5a3a984a0e167e63aacd04e76e78a9
python3 -I -B benchmarks/collections/run.py --replay ./spider --wcxb "$work/wcxb"
```

## Run all readers

Keep the same working directory and WCXB repository. Use `--development` in place of `--measure` to run only the 72 development pages. Add `--frozen` to `--measure` or `--verify` to require the original Spider binary hash for a new report.

```sh
python3.12 -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt
"$py" -I -B benchmarks/collections/run.py --measure --candidate ./spider \
  --wcxb "$work/wcxb" --output "$work/comparison.json"
"$py" -I -B benchmarks/collections/run.py --verify --output "$work/comparison.json"
```

The runner saves to a new path. The original measurement used `--freeze ./spider` to create the executable and source record once, followed by `--measure --frozen`. Retain the supplied record when repeating the comparison.

## Rebuild the sample

Set `articles`, `snippets`, `readability` and `dragnet` as in the [earlier overlap audit](../unseen/README.md#repeat-the-overlap-audit). Only the sample selection script needs those four corpora.

```sh
"$py" -I -B benchmarks/collections/prepare_sample.py --wcxb "$work/wcxb" \
  --articles "$articles" --snippets "$snippets" --readability "$readability" \
  --dragnet "$dragnet" --output "$work/collections.json"
cmp benchmarks/collections/manifest.json "$work/collections.json"
```
