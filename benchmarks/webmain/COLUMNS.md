# Which pages improved after filtering sidebars?

Spider 0.30 improved 11 Markdown results relative to 0.29 and lowered none. The remaining 377 Markdown results and all 388 plain article results matched their earlier outputs. Trafilatura 2.4.0 still led on both Markdown groups.

These are development results. We inspected the pages to decide which columns to remove. Check the [first results on the later group](PROSPECTIVE_RESULTS.md) before estimating performance on other sites.

## Compare the two groups

We scored one output per page and format using [word and four-token F1](PROSPECTIVE.md#score-and-report). A failed or empty result counts as zero. The columns labeled **Higher** and **Lower** count page scores relative to 0.26. Empty and errors describe 0.30.

| Pages | Format | 0.26 word | 0.29 word | 0.30 word | 0.30 four-token | Trafilatura word | Higher | Lower | Empty | Errors |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 176 | Markdown | 0.8513 | 0.8513 | 0.8515 | 0.8330 | 0.8532 | 2 | 0 | 0 | 0 |
| 176 | Text | 0.8674 | 0.8674 | 0.8674 | 0.8508 | 0.8528 | 0 | 0 | 2 | 0 |
| 212 | Markdown | 0.8260 | 0.8531 | 0.8594 | 0.8412 | 0.8699 | 17 | 0 | 0 | 0 |
| 212 | Text | 0.8433 | 0.8621 | 0.8621 | 0.8461 | 0.8712 | 4 | 0 | 3 | 0 |

## Review all differences from 0.29

The main Markdown reader checks for a narrow side column dominated by links after substantial prose. On a product page it also looks for an explicitly labeled related-products grid after the product name and description. Both checks require at least eight links. See the [reader guide](../../docs/query.md#convert-a-page-to-markdown) for the limits.

The largest change came from a product page. The reader retained 81 of 92 reference tokens, but its output still included 80 other tokens. A higher score alone cannot tell you whether a removed section contained useful links.

| Page digest prefix | Group | Format | 0.29 | 0.30 | Change | Status |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| 079854a0b0 | 212 | Markdown | 0.9860 | 0.9922 | +0.0062 | ok → ok |
| 103f4d2976 | 212 | Markdown | 0.7524 | 0.9896 | +0.2371 | ok → ok |
| 11823ab6c6 | 176 | Markdown | 0.9977 | 0.9996 | +0.0018 | ok → ok |
| 407e720786 | 212 | Markdown | 0.9167 | 0.9896 | +0.0729 | ok → ok |
| 4a796e3219 | 176 | Markdown | 0.9369 | 0.9643 | +0.0274 | ok → ok |
| 634f9aaf6b | 212 | Markdown | 0.3273 | 0.6403 | +0.3130 | ok → ok |
| 65b3fce57e | 212 | Markdown | 0.9433 | 0.9955 | +0.0522 | ok → ok |
| 702754dbdf | 212 | Markdown | 0.7188 | 0.9681 | +0.2493 | ok → ok |
| 72606fae10 | 212 | Markdown | 0.7505 | 0.9108 | +0.1603 | ok → ok |
| 9659c309b9 | 212 | Markdown | 0.9981 | 0.9997 | +0.0015 | ok → ok |
| ba341b6802 | 212 | Markdown | 0.6065 | 0.8499 | +0.2434 | ok → ok |

See [the earlier comparison](STRUCTURE.md) for the changes from 0.28 to 0.29. The [current archive](columns.json) represents each result as a change from the pinned 0.26 outputs. The table above compares those changes with the [0.29 archive](structure.json).

## Reproduce the changes

From the repository root, check the archived first reports, the changed rows and the recomputed scores with Python 3.12.

```sh
r=benchmarks/webmain
python3 -I -B "$r/test_followup.py"
python3 -I -B "$r/followup.py" --verify "$r/columns.json"
```

To compare all 776 outputs, use the [pinned environment and corpus](PROSPECTIVE.md#freeze-before-scoring). Set `py` to the virtual environment’s Python and `work` to the directory containing `webmain.jsonl`. You only need the candidate executable. To save new results, use `--measure` with a new output path in place of `--replay` and its argument.

```sh
"$py" -I -B "$r/followup.py" --replay "$r/columns.json" \
  --spider ./spider --corpus "$work/webmain.jsonl"
```
