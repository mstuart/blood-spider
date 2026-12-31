# What changed on 388 known pages?

Spider 0.28.0 improved four Markdown results and four article results. The other 768 outputs had the same status, counts and digest. **Trafilatura still led in both formats on the later 212 pages.** We reviewed the failures while developing the fixes. For the first measurement on those sites, see [the comparison with the frozen readers](PROSPECTIVE_RESULTS.md).

## Scores by group

We ran `markdown --main --large-file` and `article --text --large-file` on every page. The earlier 176 pages and later 212 pages are disjoint by site. Both groups contain mixed page types. We used the same [word and four-token F1](PROSPECTIVE.md#score-and-report) as before, including zeroes for failed and empty results. A higher score means more overlap with the reference. It does not establish that every link, column or code block survived.

| Pages | Format | 0.26 word | 0.28 word | 0.28 four-token | Trafilatura word | Higher | Lower | Empty | Errors |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 176 | Markdown | 0.8513 | 0.8513 | 0.8328 | 0.8532 | 0 | 0 | 0 | 0 |
| 176 | Text | 0.8674 | 0.8674 | 0.8508 | 0.8528 | 0 | 0 | 2 | 0 |
| 212 | Markdown | 0.8260 | 0.8431 | 0.8251 | 0.8699 | 4 | 0 | 0 | 0 |
| 212 | Text | 0.8433 | 0.8621 | 0.8461 | 0.8712 | 4 | 0 | 3 | 0 |

We compared with the archived 0.26 and Trafilatura 2.4.0 results. A separate run with the optimized 0.27.0 build matched all 776 Spider baselines. Higher and lower count changes from 0.26 to 0.28. Empty and errors describe 0.28. The three remaining empty article results in the second group were archives with several stories.

## All changed results

| Page digest prefix | Group | Format | 0.26 | 0.28 | Change | Status |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| 0159606fca | 212 | Markdown | 0.0084 | 0.9122 | +0.9038 | ok → ok |
| 2521344047 | 212 | Markdown | 0.0755 | 0.8732 | +0.7977 | ok → ok |
| a7ec7496b3 | 212 | Markdown | 0.0030 | 0.9995 | +0.9965 | ok → ok |
| e752852b0d | 212 | Markdown | 0.0000 | 0.9262 | +0.9262 | error → ok |
| 48fa9da7c6 | 212 | Text | 0.0000 | 0.9998 | +0.9998 | empty → ok |
| 84829ddd8b | 212 | Text | 0.0000 | 1.0000 | +1.0000 | empty → ok |
| 9f9c86d104 | 212 | Text | 0.0000 | 0.9951 | +0.9951 | empty → ok |
| a4a5deea38 | 212 | Text | 0.0000 | 0.9964 | +0.9964 | empty → ok |

The first changed page contained a very long scrolling strip only three pixels high. The next two pages were link directories. The main filter now recognizes a dominant directory of grouped subjects or numbered chapters. The fourth page had 54 nested pairs of bold and italic tags. Collapsing repeated emphasis in deep documents let it fit within the existing writer limit.

Four pages had a single story inside an outer container that suggested secondary content. The article reader can revisit such a container when the first pass finds no article. A matching title or a distinct main column helps distinguish a misplaced story from site navigation.

## Reproduce the changes

From the repository root, check the archived first reports, the changed rows and the recomputed scores with Python 3.12.

```sh
r=benchmarks/webmain
python3 -I -B "$r/test_followup.py"
python3 -I -B "$r/followup.py" --verify "$r/followup.json"
```

To compare all 776 outputs, use the [pinned environment and corpus](PROSPECTIVE.md#freeze-before-scoring). Set `py` to the virtual environment’s Python and `work` to the directory containing `webmain.jsonl`. You only need the candidate executable. To save new results, use `--measure` with a new output path in place of `--replay` and its argument.

```sh
"$py" -I -B "$r/followup.py" --replay "$r/followup.json" \
  --spider ./spider --corpus "$work/webmain.jsonl"
```
