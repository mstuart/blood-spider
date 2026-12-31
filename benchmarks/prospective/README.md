# Preregister the final WCXB article comparison

Compare **Spider 0.22.0 minus Trafilatura 2.4.0** on mean page word F1 across all 295 articles from 291 registrable domains. Report Spider 0.22.0 minus Spider 0.21.0 on the same pages as the release comparison. Keep the first complete comparison regardless of outcome. Disclose interrupted runs and protocol deviations. Treat any subsequent reader development on these pages as regression work.

This protocol uses the remaining reserve from the [earlier domain split](../reserved/README.md). It covers saved article text. It cannot establish accuracy on non-articles, performance on live sites, or an overall scraper ranking. The pages belong to the public development split of Murrough Foley's [Web Content eXtraction Benchmark](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9), © 2026 Murrough Foley, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Earlier automated overlap audits processed the pages. Other readers may have seen them. The [article protocol](../wcxb/PROTOCOL.md) explains the model-assisted annotations, human review, and possible bias. Publish hashes and derived counts only.

## Audit membership before opening the reserve

Run from the Spider repository root with Python 3.12. The metadata audit and synthetic tests require only the standard library. Neither opens the corpus.

```sh
python3 -I -B benchmarks/prospective/run.py --select
python3 -I -B benchmarks/prospective/test.py
```

Start with the [670 preselected development IDs](../reserved/preselection.json). Apply the [45 published exclusions](../reserved/manifest.json) by domain. Take every remaining ID whose domain hash, prefixed with `blood-spider:1700:` and hashed again with SHA-256, starts with a hexadecimal digit from 8 through f. Keep the original split seed. Check that the complement consists of exactly the 330 earlier evaluation IDs. Check both IDs and domain hashes against those 330 articles, the [150 test articles](../wcxb/manifest.json), and the [72 and 90 listings and collections](../collections/manifest.json) also used by the controls comparison. Abort on overlap. Never substitute pages.

The SHA-256 of the compact, sorted JSON mapping from ID to domain hash must be `12a546bf578c01eef13978cac0eb8c131fcde23f15e67415f4608cf7d3827129`. This check establishes membership only. Historical URL, text, and input overlap checks are described in the [original audit](../reserved/select_domains.py). They can miss aliases and shared templates.

## Freeze the comparison

For the original run, install the [pinned dependencies](../articles/requirements.txt) in a Python 3.12 environment. Use trusted Spider executables. Freeze the two executable hashes, versions, protocol, selection inputs, and scoring code before reading any reserved HTML or labels for this experiment.

```sh
work=$(mktemp -d)
python3.12 -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt
"$py" -I -B benchmarks/prospective/run.py --freeze \
  --candidate ./spider --previous ./spider-0.21.0
```

Commit `benchmarks/prospective/freeze.json` with this protocol, the runner, and the reader changes before measurement. The command refuses to replace an existing freeze. For reproduction, keep the committed freeze and use the exact binaries. To check a different build, use replay.

## Run once on all 295 articles

Use Git and the environment above. Skip the first two commands if the pinned WCXB repository is already available at `$work/wcxb`. Choose a new report path.

```sh
git init -q --bare "$work/wcxb"
git -C "$work/wcxb" fetch --depth 1 https://github.com/Murrough-Foley/web-content-extraction-benchmark.git c039d5ee9f5a3a984a0e167e63aacd04e76e78a9
"$py" -I -B benchmarks/prospective/run.py --measure --wcxb "$work/wcxb" \
  --candidate ./spider --previous ./spider-0.21.0 --output "$work/results.json"
python3 -I -B benchmarks/prospective/run.py --verify --output "$work/results.json"
```

Before scoring, read only the selected development blobs. For each ID, reconstruct the original row in order with the domain hash, uncompressed HTML hash, raw label file hash, UTF-8 main content hash, lowercase word count, required snippet count, and unwanted snippet count. Hash the complete ID-to-row mapping with SHA-256 using sorted keys and compact JSON separators. Require the original `reserve_sha256` of `1dec8a457b4a3ecaa2452d4e6410abd0edf6d42ab7d92882ba1b47b8339c17bf` before invoking any reader on any page.

Run each Spider binary in a fresh process with `article FILE --text` and a 30-second timeout. Exit 1 with blank output counts as abstention. Other nonzero exits, invalid UTF-8, and timeouts count as errors. Give Trafilatura the same HTML decoded as UTF-8, with `include_comments=False` and otherwise default settings. Count `None` as abstention and exceptions as errors. Supply no URL, rendering, or page type. Keep all failures and abstentions as empty predictions.

## Score and report

Use the [WCXB scorer](../wcxb/run.py). Count repeated words with Python `re.findall(r"\w+", text.lower())`, ignoring order. Calculate precision, recall, and F1 separately on each page, scoring zero for no overlap. Average each metric over all 295 pages. Report the observed mean F1 differences and paired 95% bootstrap intervals. Sample 291 domains with replacement 10,000 times using seed 2200. Keep every page of each sampled domain, including repetitions. Use the inclusive 2.5th and 97.5th percentiles of the page-weighted differences.

Report exact case-sensitive token matches, empty predictions, abstentions, errors, four-token F1, and snippet rates as secondary measures. Four-token F1 uses the harmonic mean of mean precision and mean recall, omitting empty predictions from mean precision. For each snippet category, average the fraction of lowercase substrings found per page over pages with labels in that category.

## Verify and replay

Archive the first report as `benchmarks/prospective/results.json`. In that directory, run `sha256sum freeze.json results.json > results.sha256` once. From the repository root, check the archive or compare any trusted executable with the recorded candidate.

```sh
python3 -I -B benchmarks/prospective/run.py --verify
python3 -I -B benchmarks/prospective/run.py --replay ./spider --wcxb "$work/wcxb"
```

The verifier checks the committed protocol, fixture commitment, reader identities, per-page counts and statuses, summaries, and intervals. The report's `ids` give the order of the reader rows and `columns` define their fields. The separate `reference_tokens` array counts case-sensitive tokens for four-token scoring. Offline verification cannot prove what the readers returned. Replay checks the candidate's output hash, status, and counts on every page. Use `--output` with either command to check a separate report without requiring the archive checksums.
