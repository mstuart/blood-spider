# Extract Russian news on unfamiliar sites

**Trafilatura had the higher average score.** Spider 0.39 prose scored **0.8328** for article text, compared with **0.8652** for Trafilatura 2.4.0. The paired difference was −0.0324, with a 95% interval from −0.0740 to +0.0043. That interval includes a tie. Neither reader led on every layout.

If you process an archive with many publishers, look at the site averages. They give each of the 105 sites the same weight. The page averages give more influence to a site with ten pages than one with a single page. On this collection the gap in word F1 shrinks to 0.0095 when every page has the same weight.

[See the 0.42 follow-up](#compare-later-builds) for the effect of reading stories that surround empty placeholders.

## Compare the first results

The [selection](README.md) contains 625 article pages from the Russian [ISPRAS news dataset](https://github.com/ispras/news-page-dataset/tree/fc8a98ffe2454bfcb8c58e44cfce69f4132cd39c). The target is the annotated body. A headline, byline or related link can lower precision. Missing text lowers recall. Four-word F1 gives credit for matching short sequences.

| Reader | Site word F1 | Site four-word F1 | Page word F1 | Page four-word F1 | With text | Empty |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.39 prose | 0.8328 | 0.7672 | 0.8572 | 0.7876 | 613 | 12 |
| Trafilatura 2.4.0 text | 0.8652 | 0.7972 | 0.8667 | 0.7965 | 625 | 0 |
| Spider 0.38 article text | 0.8305 | 0.7646 | 0.8354 | 0.7666 | 599 | 26 |
| Spider 0.39 prose Markdown | 0.8306 | 0.7650 | 0.8552 | 0.7856 | 613 | 12 |
| Trafilatura 2.4.0 Markdown | 0.8650 | 0.7968 | 0.8664 | 0.7959 | 625 | 0 |

All readers finished without timeouts, size rejections or execution errors. Empty pages score zero. Both Markdown outputs went through the same text projection. These scores say nothing about formatting fidelity.

### How often did Spider win?

Each cell counts higher, lower and tied word F1 scores for the first reader in the pair. The final column gives a paired 95% interval for the site mean difference. Only the first row was the primary comparison.

| Pair | Pages higher / lower / tied | Sites higher / lower / tied | Difference (95% interval) |
| --- | ---: | ---: | ---: |
| Prose vs. Trafilatura text | 294 / 154 / 177 | 53 / 34 / 18 | −0.0324 (−0.0740 to +0.0043) |
| Prose vs. article text | 155 / 147 / 323 | 26 / 37 / 42 | +0.0023 (−0.0466 to +0.0525) |
| Article text vs. Trafilatura text | 279 / 148 / 198 | 56 / 28 / 21 | −0.0347 (−0.0763 to +0.0026) |
| Prose Markdown vs. Trafilatura Markdown | 280 / 168 / 177 | 52 / 37 / 16 | −0.0344 (−0.0760 to +0.0024) |

Spider won more often than it lost against Trafilatura, but its losses were larger. Ten of the twelve empty prose results came from one site. Check both empty outputs and pages where a reader returns only a fragment. Counting nonempty results alone can hide serious omissions.

## Verify the comparison

We published the [protocol](https://github.com/mstuart/blood-spider/commit/e19b5e2), [clarifications](https://github.com/mstuart/blood-spider/commit/edcdd56), [selected inputs](https://github.com/mstuart/blood-spider/commit/377d88d) and [frozen evaluator](https://github.com/mstuart/blood-spider/commit/26a2570) before scoring. We then published [the first complete report](https://github.com/mstuart/blood-spider/commit/ea32e06) before reviewing scores or failures. The first measurement completed in one run with no changes to the protocol. The [replay instructions](EXPERIMENT.md) cover both score verification and running all 3,125 reader calls offline.

The screen checked the sites against 14,308 earlier records. It cannot rule out shared templates or prior use of these pages by third parties. Differences in annotation and language also limit how far these numbers generalize.

## Compare later builds

Treat all later results on these pages as development measurements. The [0.41 build](layouts41.json) reproduced all 1,250 Spider 0.39 prose observations, including the empty results. Improvements on [older table layouts](../daniel/LAYOUTS.md) did not carry over to this sample.

In [0.42](layouts42.json), both prose modes recovered ten stories from one site. The articles used line breaks around empty elements inside the story body. In both modes all ten improved on word and four-word F1. The other 615 tied, including two empty results. No reader timed out or failed.

| Reader | Site word F1 | Site four-word F1 | Page word F1 | Page four-word F1 | With text | Empty |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.42 prose | 0.8420 | 0.7758 | 0.8727 | 0.8020 | 623 | 2 |
| Trafilatura 2.4.0 text | 0.8652 | 0.7972 | 0.8667 | 0.7965 | 625 | 0 |
| Spider 0.42 prose Markdown | 0.8395 | 0.7733 | 0.8701 | 0.7994 | 623 | 2 |
| Trafilatura 2.4.0 Markdown | 0.8650 | 0.7968 | 0.8664 | 0.7959 | 625 | 0 |

The page average now favors Spider. The site average still favors Trafilatura. Spider text scored higher on 54 sites and lower on 33, with 18 ties. Its losses outweighed its wins. The paired 95% interval for the site difference spans −0.0627 to +0.0112 for text and −0.0650 to +0.0088 for Markdown. Both include a tie. Use the original comparison above to judge performance before we examined the pages.

From the repository root, verify the saved counts without a browser, third-party packages or the original pages.

```sh
r=benchmarks/ispras
python3 -IBS "$r/development.py" --verify "$r/layouts41.json"
python3 -IBS "$r/development.py" --verify "$r/layouts42.json" --against "$r/layouts41.json"
```

To check a new reader, use the [offline Python environment and data](EXPERIMENT.md#replay-the-readers-offline). Set `work` to a directory outside the checkout with `russian.json`. Choose a new report path.

```sh
"$py" -IB "$r/development.py" --measure "$work/build.json" \
  --spider ./spider --source "$work/russian.json" --against "$r/layouts41.json"
"$py" -IB "$r/development.py" --replay "$work/build.json" \
  --spider ./spider --source "$work/russian.json"
```

Each development run uses the original pages and scoring rules. It reruns both Spider prose modes and compares them with the published Trafilatura results. Replay checks the version and every page's output digest, status and token counts. A local binary can differ from the measured binary even when every output matches.
