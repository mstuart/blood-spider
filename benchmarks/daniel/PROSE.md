# Prose extraction on archived news

Spider 0.39.0 [prose](../../docs/query.md#read-the-body-of-a-story) scored lower than both [original readers](RESULTS.md) on this DAnIEL sample. Mean word F1 across 385 sites was **0.7996 for plain text** and **0.7950 for Markdown**, compared with 0.8785 for Spider 0.28.0 article and 0.8535 for Trafilatura 2.4.0. All 1,171 news pages from 2011–2012 are development data. These results cannot predict performance on unfamiliar publishers.

| Reader | Word F1 by site | Word F1 by page | Four-token F1 by site | Four-token F1 by page | Empty |
| --- | ---: | ---: | ---: | ---: | ---: |
| Prose text | 0.7996 | 0.8256 | 0.7859 | 0.8133 | 8 |
| Prose Markdown | 0.7950 | 0.8211 | 0.7811 | 0.8086 | 8 |
| Article | 0.8785 | 0.8917 | 0.8698 | 0.8839 | 6 |
| Trafilatura | 0.8535 | 0.8612 | 0.8419 | 0.8494 | 0 |

The prose modes returned no text on the same eight pages. Both recovered three of the six empty article results and missed five pages where article returned text. No reader had errors or timeouts.

| Word F1 comparison | Site difference | Paired 95% interval | Pages higher | Lower | Tied |
| --- | ---: | ---: | ---: | ---: | ---: |
| Text minus article | -0.0789 | -0.0997 to -0.0589 | 229 | 726 | 216 |
| Text minus Trafilatura | -0.0539 | -0.0751 to -0.0332 | 405 | 686 | 80 |
| Markdown minus article | -0.0836 | -0.1044 to -0.0635 | 220 | 750 | 201 |
| Markdown minus Trafilatura | -0.0586 | -0.0799 to -0.0377 | 390 | 705 | 76 |

The [two later boundary checks](../publishers/PROSE.md) produced the same counts, statuses and output digests on all 1,171 pages in both modes. Use `--replay` with these builds to check them against the first prose report.

## How the comparison works

Each mode reads the same local HTML in a fresh process, with `--large-file` and a 30-second timeout. The Markdown run adds `--markdown`. The [WebMainBench projection](../webmain/run.py) renders Markdown as CommonMark with tables and extracts text before tokenization. Both modes use the original plain references. The scores measure text overlap, so they cannot tell you whether links or formatting survived.

The [runner](prose.py) pairs each page with the frozen Spider 0.28.0 `article` and Trafilatura 2.4.0 text observations. The [original scorer](EXPERIMENT.md#score-and-verify) counts repeated words and consecutive four-token sequences. Site means weight publishers equally. For each word F1 comparison, the runner averages paired differences within each site and resamples whole sites 10,000 times for the 95% interval. The intervals describe variation within this development sample.

All page means and win counts include failures. Blank output, including exit 1 with blank stdout, counts as `empty`. Other nonzero exits, launch errors, invalid UTF-8, and projection failures count as `error`. Both statuses and `timeout` score zero. Nonblank output with no tokens counts as `ok` and scores zero.

## Check the report

Run these commands from the repository root with Python 3.12. Verification needs only the standard library. It checks the frozen baseline, page and mode coverage, counts, statuses, digests, and recomputed summaries. We blocked network connections for measurement and replay. Both runs matched on all 2,342 statuses, counts, and output digests.

```sh
d=benchmarks/daniel
python3 -I -B "$d/test_prose.py"
python3 -I -B "$d/prose.py" --verify "$d/prose.json"
```

The [report](prose.json) records each observation as predicted tokens, matching words, matching four-token sequences, status, and SHA-256 of the original UTF-8 output including whitespace. Failed and blank outputs use the empty digest. The report omits page content and predictions.

## Replay or measure a build

[Prepare the verified Waddle archive](README.md#reproduce-the-audit) outside the checkout. Keep `$work` from those instructions and set `d=benchmarks/daniel`. Use CPython 3.12.14 on Linux x86-64 and place the Spider 0.39.0 executable at `./spider`.

```sh
python3.12 -m venv "$work/prose-env"
py="$work/prose-env/bin/python"
"$py" -m pip install lxml==6.2.1 markdown-it-py==4.0.0 mdurl==0.1.2
```

Disable network access before running either command. The runner checks the corpus tree, selected inputs and references, languages, and reference lengths before invoking Spider. It reuses the frozen baselines, so you only need the prose executable.

```sh
"$py" -I -B "$d/prose.py" --replay "$d/prose.json" \
  --archive "$work/waddle.tar.gz" --spider ./spider
```

A successful replay matches both modes on all 1,171 pages. It prints the tested executable version and SHA-256, which may differ between builds. To measure a different build, replace `./spider` with its path and choose a new output file.

```sh
"$py" -I -B "$d/prose.py" --measure "$work/prose.json" \
  --archive "$work/waddle.tar.gz" --spider ./spider
```
