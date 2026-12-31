# How well did Spider read articles from unfamiliar publishers?

Trafilatura 2.4.0 led Spider 0.37.0 by **0.1221** in site-averaged word F1. Spider kept more of the reference words and included substantially more text outside the reference. When you need clean article text from a similar source, try Trafilatura first or compare both outputs with a sample of edited articles.

The [first comparison](results.json) covers 191 articles on 97 sites. It uses Spider’s `markdown INPUT --main --large-file` command. We tested the [dedicated article reader](FOLLOWUP.md) separately after seeing these results. The [protocol](PROTOCOL.md) specified the readers, exclusions and primary measure before selection. Each publisher site has equal weight.

| Reader | Word F1 by site | Four-word F1 by site | Word F1 by page | Four-word F1 by page |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.36.0 | 0.7964 | 0.7845 | 0.7959 | 0.7839 |
| Spider 0.37.0 | 0.8011 | 0.7892 | 0.8008 | 0.7887 |
| Trafilatura 2.4.0 | 0.9233 | 0.9128 | 0.9226 | 0.9120 |

Every reader returned text on every page. The run had no errors, timeouts or empty outputs.

## How large was the difference?

The table subtracts each comparator’s score from Spider 0.37.0 on the same page. The mean and 95% bootstrap interval use sites. Win, loss and tie counts use pages.

| Comparator | Score | Mean difference | Paired 95% interval | Wins | Losses | Ties |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| Trafilatura | Word F1 | −0.1221 | −0.1501 to −0.0964 | 5 | 186 | 0 |
| Trafilatura | Four-word F1 | −0.1236 | −0.1526 to −0.0958 | 7 | 184 | 0 |
| Spider 0.36 | Word F1 | +0.0047 | +0.0014 to +0.0091 | 14 | 0 | 177 |
| Spider 0.36 | Four-word F1 | +0.0047 | +0.0014 to +0.0090 | 14 | 0 | 177 |

## Where did Spider lose points?

The following diagnostic uses the published per-page counts. Average precision is the share of predicted words that matched, computed on each page and then averaged. Recall uses the reference word count as the denominator. These are secondary measurements.

| Reader | Mean precision | Mean recall | Total predictions | Matched words |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.36 | 0.7029 | 0.9942 | 286,283 | 197,818 |
| Spider 0.37 | 0.7097 | 0.9942 | 284,465 | 197,818 |
| Trafilatura | 0.9009 | 0.9708 | 219,646 | 195,112 |

Spider 0.37 removed 1,818 words from the previous release’s output with the same total number of word matches. Against Trafilatura, it returned 64,819 more words for 2,706 additional matches. The reference is the supplied article text. Captions, headings and other useful parts of a full page can count as extra text here.

## How to interpret this run

We [registered the plan](https://github.com/mstuart/blood-spider/commit/90e9231), [published the selection](https://github.com/mstuart/blood-spider/commit/875050d), [froze the executable and protocol hashes](https://github.com/mstuart/blood-spider/commit/37d8964) and [published the first complete report](https://github.com/mstuart/blood-spider/commit/5a6bb88) before reviewing individual errors. The full measurement ran once without interruption or a change to the plan. [Verify the scores or reproduce the predictions](README.md#check-the-predictions).

The selection excluded sites and near-duplicates found in the recorded earlier datasets. It cannot rule out shared templates, missing historical URLs or overlap with the development data of another reader. The collection is mostly English news. Use other samples for product lists, documentation and forums. Later experiments on these articles count as development work.
