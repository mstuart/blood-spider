# Which links belong to the lesson?

Spider 0.33 improved four Markdown outputs on the first 176 WebMainBench pages. It matched all 212 later outputs and all 388 plain-text results from [Spider 0.30](COLUMNS.md). We used the examples to develop both changes. Use the [earlier comparison on unfamiliar sites](PROSPECTIVE_RESULTS.md) to see what happened before review.

## What did the filter remove?

Two lessons included many buttons that led to related topics. On one, the output shrank from 1,263 tokens to 258 and retained all 199 matching tokens. The other shrank from 519 to 111 and lost three token matches. Its F1 rose, but it still missed most of the reference. Two other pages included linked side columns. Removing them retained all previously matched tokens.

[Main Markdown](../../docs/query.md#keep-the-main-content) checks for groups after prose. It keeps lists, ordinary in-text links and labeled references in these layouts. Use full Markdown if the navigation itself is useful to your readers.

## Compare all 388 pages

The table shows mean F1 by page. Higher and lower count changes since 0.26. The four-token score accounts for local word order. Trafilatura 2.4 scored higher on both formats in the 212-page group.

| Pages | Format | 0.26 word | 0.30 word | 0.33 word | 0.33 four-token | Trafilatura word | Higher | Lower | Empty | Errors |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 176 | Markdown | 0.8513 | 0.8515 | 0.8580 | 0.8389 | 0.8532 | 6 | 0 | 0 | 0 |
| 176 | Text | 0.8674 | 0.8674 | 0.8674 | 0.8508 | 0.8528 | 0 | 0 | 2 | 0 |
| 212 | Markdown | 0.8260 | 0.8594 | 0.8594 | 0.8412 | 0.8699 | 17 | 0 | 0 | 0 |
| 212 | Text | 0.8433 | 0.8621 | 0.8621 | 0.8461 | 0.8712 | 4 | 0 | 3 | 0 |

## Inspect every changed result since 0.30

| Page digest prefix | Group | Format | 0.30 | 0.33 | Change | Status |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| 31e6dd68a1 | 176 | Markdown | 0.2707 | 0.8559 | +0.5852 | ok → ok |
| 52af3910d9 | 176 | Markdown | 0.1390 | 0.4176 | +0.2786 | ok → ok |
| c9aa7ab389 | 176 | Markdown | 0.4206 | 0.6821 | +0.2615 | ok → ok |
| f5e7401002 | 176 | Markdown | 0.9651 | 0.9807 | +0.0156 | ok → ok |

## Reproduce the changes

From the repository root, check the archived first reports, the changed rows and the recomputed scores with Python 3.12.

```sh
r=benchmarks/webmain
python3 -I -B "$r/test_followup.py"
python3 -I -B "$r/followup.py" --verify "$r/panels.json"
```

To compare all 776 outputs, use the [pinned environment and corpus](PROSPECTIVE.md#freeze-before-scoring). Set `py` to the virtual environment’s Python and `work` to the directory containing `webmain.jsonl`. You only need the candidate executable. To save new results, use `--measure` with a new output path in place of `--replay` and its argument.

```sh
"$py" -I -B "$r/followup.py" --replay "$r/panels.json" \
  --spider ./spider --corpus "$work/webmain.jsonl"
```
