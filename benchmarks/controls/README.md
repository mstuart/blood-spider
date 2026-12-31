# Replay saved-file options on WCXB

These are development replays of **162 previously scored pages**. The [0.18 comparison](../collections/README.md) calls the groups `development` (72 WCXB test pages) and `evaluation` (90 WCXB dev pages). Both informed later work. Keep the groups separate and use neither as independent evidence of generalization. The runner opens only the listings and collections in the [pinned manifest](../collections/manifest.json). It does not use reserved articles.

## Results on saved listings and collections

| Group | Collection options | Precision | Recall | Mean word F1 | Better / worse / tied |
| --- | --- | ---: | ---: | ---: | ---: |
| 72 pages | Default | 0.6952 | 0.9609 | 0.7754 | — |
| 72 pages | Filter controls | 0.7471 | 0.9491 | 0.8074 | 41 / 6 / 25 |
| 90 pages | Default | 0.6838 | 0.8924 | 0.7438 | — |
| 90 pages | Filter controls | 0.7284 | 0.8823 | 0.7683 | 55 / 7 / 28 |
| 90 pages | Large file | 0.6882 | 0.9035 | 0.7502 | 1 / 0 / 89 |
| 90 pages | Both options | 0.7331 | 0.8934 | 0.7749 | 56 / 7 / 27 |

The filter improved mean precision in both groups, but it removed useful text on some pages. It stays optional. Compare `--filter-controls` with the default on your own pages. Use `--large-file` only for a trusted local file over 2 MiB. It recovered the previously rejected page. It changed no prediction on the 72 smaller files.

The article reader with the higher file limit also processed the oversized input. Its 90-page mean F1 rose from 0.53332 to 0.53338. The two readers serve different purposes. Use the collection reader for a list of links.

## Method

Each new result is paired with the corresponding default reader from the [frozen Spider 0.18 report](../collections/results.json). The 0.19 CLI runs four times per page, always with `--text`.

| Label | Command | Extra options | 0.18 baseline |
| --- | --- | --- | --- |
| `filtered` | collection | `--filter-controls` | collection |
| `large` | collection | `--large-file` | collection |
| `both` | collection | `--filter-controls --large-file` | collection |
| `article_large` | article | `--large-file` | article |

## Run from the repository root

Use Python 3.12, Git, a trusted Spider executable and a local WCXB Git repository containing commit `c039d5ee9f5a3a984a0e167e63aacd04e76e78a9`. See the [original setup instructions](../collections/README.md#replay-spider). No third-party Python packages are required. Measurement requires Spider 0.19.0 and creates a new file without overwriting earlier results.

```sh
wcxb=/path/to/wcxb
out=$(mktemp -d)/controls.json
python3 -I -B benchmarks/controls/run.py --measure --candidate ./spider --wcxb "$wcxb" --output "$out"
python3 -I -B benchmarks/controls/run.py --verify --output "$out"
python3 -I -B benchmarks/controls/run.py --replay ./spider --wcxb "$wcxb" --output "$out"
```

Omit `--output` to use `benchmarks/controls/results.json` for any action. Verification needs neither the executable nor the corpus. It validates the frozen protocol and baseline, fixture order and digests, row constraints, scores and paired counts. Save the printed report SHA-256 separately if you need to detect changes to the file itself. Only replay checks all 648 outputs against a running binary. It allows a different version or binary hash and requires the executable to stay unchanged throughout the run.

## Interpret the report

Each group has ordered page IDs, decompressed HTML SHA-256 digests and one row per option and page. The `columns` field defines the counts, status and prediction digest. Under `scores`, each option has separate summaries for all pages, listings and collections. Wins and losses compare per-page word F1 exactly from integer counts. Ties can include changed text. The `changed` count includes a different output digest or status. The `delta` field is the difference between mean page F1 scores.

The [original protocol](../collections/PROTOCOL.md) defines reference matching, snippets, eligibility and limitations. Missing text, abstentions, timeouts and errors remain in the denominator with zero word F1. Error rows use the empty prediction digest. Status codes alone do not explain why a reader failed. The larger file limit changes input eligibility. Comparisons across releases cannot isolate an option's effect from other implementation changes. These scores measure text recovery on selected pages and say little about link targets, crawling performance or extraction on new sites.
