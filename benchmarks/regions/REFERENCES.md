# What changed on the 5,593 mixed pages?

Spider 0.38 recovered **30,344 reference words on six pages** and removed 15,810 unmatched words from 13 others. Compared with 0.37, none of the 5,593 pages lost a word or a four-word match. All 19 changed pages improved on both measures. The other 5,574 produced the same output.

These pages informed the changes. Use the [original 0.33 comparison](RESULTS.md) for the first result on unfamiliar sites. On a [separate set of 191 news articles](../publishers/FOLLOWUP.md), 0.38 reproduced the 0.37 article and main Markdown outputs. The changes here did not improve those articles.

## What did the first attempt get wrong?

A labeled dialog can contain the only copy of a table or a set of reference notes. The [first attempt](dialogs.json) retained substantial tables, cell documents and code examples. It also filtered groups of recommended links. Twenty pages improved. Two pages gained 349 extra words between them without gaining any matches.

Both had code samples in dialogs next to much longer documents. Spider now checks whether the dialog accounts for at least one quarter of the remaining unlinked text before keeping a standalone code sample. The check applies in either document order. Tables and cell documents have separate checks.

The [second attempt](samples.json) fixed both regressions and recovered two stories from side columns when the other columns contained links or a form.

## Why did we give up three improvements?

A [replay on 388 other pages](../webmain/samples38.json) found two pages with similar sharing widgets. One reference included the HTML snippet. Keeping it raised word F1 from 0.236 to 0.562. The other excluded the snippet. Including it added 136 words without gaining a match and dropped word F1 from 0.916 to 0.534.

The [final reader](references.json) skips standalone dialogs that combine linked HTML code and multiple buttons. Full Markdown still includes the snippet. This choice gives up 412 matched words across three pages in the larger collection relative to the second attempt. It restores the [0.37 outputs](../webmain/layouts37.json) on all 388 other pages. All 507 conversational pages in the larger collection produced the same output as 0.37.

## How large was the effect?

The table gives each of the 4,611 sites equal weight. The four-word score counts overlapping sequences in their original order. The last two columns compare page-level word F1 with 0.37.

| Reader | Word F1 | Four-word F1 | Higher | Lower |
| --- | ---: | ---: | ---: | ---: |
| [Spider 0.37](layouts.json) | 0.797686 | 0.774293 | — | — |
| [First 0.38 attempt](dialogs.json) | 0.798845 | 0.775449 | 20 | 2 |
| [Second 0.38 attempt](samples.json) | 0.799288 | 0.775903 | 22 | 0 |
| [Spider 0.38](references.json) | 0.799186 | 0.775800 | 19 | 0 |
| [Trafilatura 2.4](results.json) | 0.818034 | 0.790726 | — | — |

Spider still trailed Trafilatura by 0.0188 in site-averaged word F1. The 0.38 changes affected fewer than 1% of these pages. A single long table can contribute thousands of word matches without moving the average very far.

## Verify the changes

Use Python 3.12 from the repository root. Comparing two reports needs only the standard library.

```sh
r=benchmarks/regions
python3 -IB "$r/compare_development.py" "$r/layouts.json" "$r/dialogs.json"
python3 -IB "$r/compare_development.py" "$r/layouts.json" "$r/samples.json"
python3 -IB "$r/compare_development.py" "$r/layouts.json" "$r/references.json"
```

To compare actual reader output, use [the same Python environment and source collection](README.md) and an optimized 0.38 executable. Run offline.

```sh
"$py" -IB "$r/development.py" --replay "$r/references.json" \
  --full "$work/regions.jsonl.gz" --spider ./spider
```
