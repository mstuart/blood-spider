# Compare prose extraction during development

Use [prose.py](prose.py) to compare a Spider build that supports `prose` with four earlier readers or settings on 191 articles from 97 sites. These articles are **development data**. The [first comparison](RESULTS.md) predates the prose experiments. Use a separate sample to test how well a tuned reader works on unfamiliar publishers.

## What changed in 0.39

On the 191 articles, the final Markdown reader scored **0.9446** word F1 averaged by site. Trafilatura scored **0.9233** with the same Markdown projection. The paired difference was +0.0213, with a descriptive 95% interval of +0.0034 to +0.0436. Spider scored higher on 87 pages, lower on 44 and tied on 60. Both prose modes returned text on every page. The rules were developed on this collection.

| Development build | Text word F1 | Markdown word F1 | Markdown four-token F1 |
| --- | ---: | ---: | ---: |
| [Visible sections](sections.json) | 0.9391 | 0.9390 | 0.9308 |
| [Check both boundaries against JSON-LD](boundaries.json) | 0.9445 | 0.9444 | 0.9358 |
| [Keep a substantial lead](prose.json) | 0.9447 | 0.9446 | 0.9365 |

Using JSON-LD boundaries improved nine pages and hurt three. The opening paragraphs of some articles were missing from the metadata. The last build kept introductory passages long enough to anchor an article. Against the first build, word F1 rose on seven pages and stayed the same on 184. It still lost six matching words across three pages. One page accounted for much of the gain. The plain reader dropped 5,349 unmatched tokens there while retaining all 242 matches.

On [1,171 older news pages](../daniel/PROSE.md), the plain reader scored 0.7996, behind the earlier article reader at 0.8785. The two boundary changes left those results unchanged. For a new archive, compare both `article --text` and `prose` on a sample before selecting a reader.

## Measure a build

Start at the repository root. Use the [publisher archive and Python environment](README.md#reproduce-the-selection), with `$py` pointing to the environment's Python executable and `$work` outside Git. Set `$candidate` to your build and `$baseline` to the official Linux x86-64 Spider 0.37.0 executable. The runner checks the baseline against [freeze.json](freeze.json).

Run offline. Choose a new report path for each measurement.

```sh
r=benchmarks/publishers
archive="$work/news.tar.gz"
report="$work/prose.json"
python3 -I -B -S "$r/test_prose.py"
"$py" -I -B "$r/prose.py" --measure "$report" \
  --source "$archive" --binary "$candidate" --baseline-binary "$baseline"
```

The runner checks the saved HTML and reference digests. It starts three fresh processes per page, each with a 30-second deadline. Each command receives the same local HTML file under a fixed name. Only the scorer reads the article reference. Keep the archive, page text and reader output outside Git.

| Report key | Command | Scoring input |
| --- | --- | --- |
| `text` | `spider prose INPUT --large-file` | Plain text |
| `markdown` | `spider prose INPUT --large-file --markdown` | [Rendered Markdown text](../webmain/run.py) |
| `spider_037_article_large` | Spider 0.37.0 `article INPUT --large-file --text` | Plain text |

## Read the comparison

Both prose modes report candidate minus comparator for word F1 and contiguous four-word F1. Positive differences favor the candidate. Use `site_f1` and `site_four` for the means with equal weight per publisher. Paired differences and intervals use the [original site bootstrap](PROTOCOL.md#record-and-compare-the-readers). Wins, losses and ties count pages.

| Comparator | Source | Site word F1 | Site four-word F1 |
| --- | --- | ---: | ---: |
| `trafilatura_markdown` | Trafilatura 2.4.0 [Markdown without comments](results.json) | 0.9233 | 0.9128 |
| `spider_037_markdown` | Spider 0.37.0 [main Markdown with `--large-file`](results.json) | 0.8011 | 0.7892 |
| `spider_037_article_default` | Spider 0.37.0 [`article INPUT --text` with the default 2 MiB limit](v037.json) | 0.9059 | 0.8984 |
| `spider_037_article_large` | Separate Spider 0.37.0 article run with the same 4 MiB file limit as prose | 0.9099 | 0.9022 |

The default article run rejected one oversized page. Enabling `--large-file` recovered that page and left the other 190 word scores unchanged. Both settings returned three empty results. The runner checks the large-file article rows against a digest reproduced in two offline runs. The report includes those rows and their comparison with the default run under `baseline_summary`.

Every page counts. Size rejections, empty results, errors, timeouts, Markdown projection failures and predictions with zero tokens score zero. Each row contains predicted token count, word hits, four-token hits, status and SHA-256 of raw stdout, including partial output on failure.

## Verify or replay a report

Verification uses the Python standard library and files in the checkout. It checks row order, counts, statuses and digests, then recomputes summaries. To compare with a previous prose report from the same runner revision, add `--against "$work/earlier.json"`. The printed `candidate_minus_earlier` values compare each mode with its counterpart.

```sh
python3 -I -B -S "$r/prose.py" --verify "$report"
python3 -I -B -S "$r/prose.py" --replay "$report" \
  --source "$archive" --binary "$candidate" --baseline-binary "$baseline"
```

Replay checks the retained HTML and reruns all three commands with the recorded executables. It compares native statuses and stdout hashes. To recompute the Markdown projection and token counts, repeat `--measure` with a new output path and compare the reports with `cmp`.

## Check for regressions in 0.42

All 191 pages across 97 sites produced the same article and prose results in [0.42](layouts42.json) as in [0.41](layouts41.json). Changes for [older articles](../daniel/LAYOUTS.md) and [Russian news layouts](../ispras/RESULTS.md#compare-later-builds) made no difference here.

```sh
p=benchmarks/publishers
python3 -IBS "$p/prose.py" --verify "$p/layouts42.json" --against "$p/layouts41.json"
```

## Check for regressions in 0.43

[Spider 0.43](layouts43.json) matched [0.42](layouts42.json) on every output digest, status and token count across 191 pages. Site mean word F1 for prose stayed at 0.9447 for text and 0.9446 for Markdown. The changes on [Russian pages](../ispras/RESULTS.md#compare-later-builds) had no effect on these 97 sites.

```sh
p=benchmarks/publishers
python3 -IBS "$p/prose.py" --verify "$p/layouts43.json" --against "$p/layouts42.json"
```

## Check for regressions in 0.44

[Spider 0.44](layouts44.json) matched the [0.43 output](layouts43.json) on all 191 pages in both prose modes. The mean word F1 across sites stayed at 0.94470 for text and 0.94460 for Markdown.

```sh
p=benchmarks/publishers
python3 -IBS "$p/prose.py" --verify "$p/layouts44.json" --against "$p/layouts43.json"
```

## Check for regressions in 0.45

On one page, [Spider 0.45](layouts45.json) dropped 24 extra words while keeping all 722 matches from [0.44](layouts44.json). Matching four-word sequences rose from 710 to 716 in both modes. The other 190 pages were unchanged. Average word F1 across sites rose from 0.94470 to 0.94479 for text and from 0.94460 to 0.94468 for Markdown.

```sh
p=benchmarks/publishers
python3 -IBS "$p/prose.py" --verify "$p/layouts45.json" --against "$p/layouts44.json"
```
