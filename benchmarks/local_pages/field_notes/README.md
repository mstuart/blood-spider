# Compare readers on twelve saved pages

We fixed the [reader source](https://github.com/mstuart/blood-spider/commit/1eccdff6697cb5c1f2448eeed9899c3a6bfe7142) and recorded these examples before running either extractor on them. Two AI agents wrote six pages each without access to the repository, previous examples or reader output. All twelve pages are fictional and covered by the [project license](../../../LICENSE).

Each agent wrote three articles and three mixed pages. An article reference includes body text and internal headings, excluding the headline, author and date. A mixed reference includes visible main content in reading order. Both omit navigation, ads and related stories. The [manifest](manifest.json) includes each reference verbatim. We checked that every reference word occurs in order on the corresponding page.

These examples test new layouts. They cannot establish accuracy on independent websites. Keep the first comparison separate from later work on these pages.

## First comparison

The [first reader](first.json) and [0.70 release](release.json) produced identical scores and statuses on all twelve pages. Both Spider builds and Trafilatura 2.4.0 returned text on every page with zero errors. Each page represents a different site. Each group gives all six pages equal weight.

| Group | Spider word F1 | Trafilatura word F1 | Spider four-token F1 | Trafilatura four-token F1 | Spider wins / losses / ties on both measures |
| --- | ---: | ---: | ---: | ---: | ---: |
| Articles | 0.99734 | 0.98791 | 0.99729 | 0.98770 | 3 / 0 / 3 |
| Mixed pages | 0.98132 | 0.99823 | 0.96710 | 0.99458 | 0 / 3 / 3 |

Spider led on articles, including the [magazine story with citations](salt-ledgers.html). Trafilatura led on mixed pages. Spider lost three service names on the [town directory](help-around-town.html), two exit codes and their explanations on the [command reference](indexer.html), and included a delivery promotion on the [potting tray page](potting-tray.html). Both readers omitted the purchase button.

## After reviewing the misses

The [revised reader](https://github.com/mstuart/blood-spider/commit/4a9c9fd412ddf7110b53a6d1c6ae6d5e15c32c11) matched Trafilatura on **all six mixed pages**. It kept linked names with their service descriptions, restored all three exit codes and skipped a promotion above the product. Both readers still missed the purchase button. The article scores stayed the same. Neither reader returned an empty answer or an error.

These [revised scores](revised.json) came from development work on the same examples. They show which omissions changed. They cannot predict the result on another site.

| Mixed page | Word F1 before / after | Four-token F1 before / after |
| --- | ---: | ---: |
| Town directory | 0.97643 / 1.00000 | 0.91409 / 1.00000 |
| Command reference | 0.94928 / 1.00000 | 0.94815 / 1.00000 |
| Potting tray | 0.96220 / 0.98940 | 0.94035 / 0.96751 |
| All six mixed pages | 0.98132 / 0.99823 | 0.96710 / 0.99458 |

[Check how many sites support the result](../../../docs/agents.md#report-how-many-sites-support-a-result) with the two saved reports. You only need Python 3.12.

## Run both readers

To rerun the comparison, [prepare the Python environment](../README.md#try-two-saved-pages) in the repository root. Use a different filename for each result.

```sh
f=benchmarks/local_pages/field_notes
"$py" -IB "$d/compare.py" "$f/manifest.json" --spider ./spider > "$work/current.json"
python3 -IBS "$d/diff.py" "$f/first.json" "$work/current.json"
```

A new score on these pages is a development result. Compare both metrics for every changed page and check whether a difference came from extra words or missing text.
