# How much surrounding text did Spider remove?

On 212 known pages, mean Markdown word F1 rose from 0.8431 in Spider 0.28 to 0.8531 in 0.29. Four stories improved. None scored lower. Trafilatura 2.4.0 still led at 0.8699. We used these pages to develop the changes. Read the [initial comparison](PROSPECTIVE_RESULTS.md) for the first results on those sites.

Spider 0.29 can select a labeled story body when it finds one article among many links. It checks for the headline and keeps short closing paragraphs and figures. Multiple competing bodies, sidebars and navigation can make the evidence too weak. Check the [full conversion](../../docs/query.md#convert-a-page-to-markdown) when a page has more than one story.

## Compare both groups

The table gives mean F1. Higher and lower count page scores relative to **0.26**. Empty and errors describe Spider 0.29. Every empty or failed result counts as zero. All 388 article text results matched 0.28. See the [previous analysis](FOLLOWUP.md) for the earlier changes.

| Pages | Format | 0.26 word | 0.28 word | 0.29 word | 0.29 four-token | Trafilatura word | Higher | Lower | Empty | Errors |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 176 | Markdown | 0.8513 | 0.8513 | 0.8513 | 0.8328 | 0.8532 | 0 | 0 | 0 | 0 |
| 176 | Text | 0.8674 | 0.8674 | 0.8674 | 0.8508 | 0.8528 | 0 | 0 | 2 | 0 |
| 212 | Markdown | 0.8260 | 0.8431 | 0.8531 | 0.8349 | 0.8699 | 8 | 0 | 0 | 0 |
| 212 | Text | 0.8433 | 0.8621 | 0.8621 | 0.8461 | 0.8712 | 4 | 0 | 3 | 0 |

## Check every change since 0.28

Across both groups, 25 Markdown outputs changed. Four scored higher and 21 tied on word F1. Changes to link syntax or code fence labels can leave the rendered words unchanged. The [documentation examples](../markdown/) check those properties separately.

| Page digest prefix | Group | Format | 0.28 | 0.29 | Change | Status |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| 00bc7093af | 212 | Markdown | 0.9694 | 0.9694 | +0.0000 | ok → ok |
| 17d12bf954 | 176 | Markdown | 0.8957 | 0.8957 | +0.0000 | ok → ok |
| 1f58fad924 | 212 | Markdown | 0.9617 | 0.9617 | +0.0000 | ok → ok |
| 2174b5b849 | 176 | Markdown | 0.9973 | 0.9973 | +0.0000 | ok → ok |
| 23ab39533f | 176 | Markdown | 0.9433 | 0.9433 | +0.0000 | ok → ok |
| 2521344047 | 212 | Markdown | 0.8732 | 0.8732 | +0.0000 | ok → ok |
| 252a983598 | 176 | Markdown | 0.9992 | 0.9992 | +0.0000 | ok → ok |
| 2de80c9f7e | 212 | Markdown | 0.9861 | 0.9861 | +0.0000 | ok → ok |
| 2f0bab14b4 | 176 | Markdown | 0.9877 | 0.9877 | +0.0000 | ok → ok |
| 4cb9dba875 | 176 | Markdown | 0.9649 | 0.9649 | +0.0000 | ok → ok |
| 548cf4be67 | 176 | Markdown | 0.2369 | 0.2369 | +0.0000 | ok → ok |
| 6b718c7d6c | 176 | Markdown | 0.9522 | 0.9522 | +0.0000 | ok → ok |
| 7305f49770 | 212 | Markdown | 0.7659 | 0.7659 | +0.0000 | ok → ok |
| 74f6b85718 | 212 | Markdown | 0.9810 | 0.9810 | +0.0000 | ok → ok |
| 7b43cdf294 | 176 | Markdown | 0.7347 | 0.7347 | +0.0000 | ok → ok |
| 8d25833130 | 212 | Markdown | 0.5180 | 0.9798 | +0.4618 | ok → ok |
| a405f3dd26 | 176 | Markdown | 0.4958 | 0.4958 | +0.0000 | ok → ok |
| ca2a115233 | 212 | Markdown | 0.9984 | 0.9984 | +0.0000 | ok → ok |
| cd46e8c6a7 | 212 | Markdown | 0.5633 | 0.9700 | +0.4067 | ok → ok |
| ced62242db | 212 | Markdown | 0.0907 | 0.8734 | +0.7826 | ok → ok |
| dad535a7f5 | 176 | Markdown | 0.9524 | 0.9524 | +0.0000 | ok → ok |
| de8e43adc8 | 212 | Markdown | 0.6673 | 0.6673 | +0.0000 | ok → ok |
| eb7ddc321c | 176 | Markdown | 0.9849 | 0.9849 | +0.0000 | ok → ok |
| f08fef0465 | 176 | Markdown | 0.8723 | 0.8723 | +0.0000 | ok → ok |
| f1f1be58e3 | 212 | Markdown | 0.4762 | 0.9370 | +0.4608 | ok → ok |

## Reproduce the changes

From the repository root, check the archived first reports, the changed rows and the recomputed scores with Python 3.12.

```sh
r=benchmarks/webmain
python3 -I -B "$r/test_followup.py"
python3 -I -B "$r/followup.py" --verify "$r/structure.json"
```

To compare all 776 outputs, use the [pinned environment and corpus](PROSPECTIVE.md#freeze-before-scoring). Set `py` to the virtual environment’s Python and `work` to the directory containing `webmain.jsonl`. You only need the candidate executable. To save new results, use `--measure` with a new output path in place of `--replay` and its argument.

```sh
"$py" -I -B "$r/followup.py" --replay "$r/structure.json" \
  --spider ./spider --corpus "$work/webmain.jsonl"
```
