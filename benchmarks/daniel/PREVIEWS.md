# What the article reader removed from news lists

Spider 0.35 improved word F1 on **23 of 1,171 articles**. All 23 came from two Russian-language sites. The other 1,148 pages matched in status, counts and output digest. We used these pages to develop the reader. See the [first comparison](RESULTS.md) for evidence on unfamiliar news sites.

## What changed?

Some news pages include a list of links to other stories, each with a short summary. Spider looks for repeated cards in a marked news list. It needs three adjacent qualifying cards and two substantial paragraphs outside the list in the selected region. See [how to review a roundup](../../docs/articles.md#separate-a-story-from-linked-previews) before importing an archive.

We replayed the same 1,171 pages from 385 sites with both the 0.34 and 0.35 readers. The 0.34 run reproduced the [0.32 scores and output digests](development.json). All three versions returned nonempty text on every page, with no errors or timeouts. Four-token F1 rewards consecutive word matches.

| Reader | Word F1 by site | Word F1 by page | Four-token F1 by site | Four-token F1 by page |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.32 and 0.34 | 0.8864 | 0.8967 | 0.8777 | 0.8888 |
| Spider 0.35 | 0.8885 | 0.9050 | 0.8797 | 0.8971 |
| Trafilatura 2.4, original run | 0.8535 | 0.8612 | 0.8419 | 0.8494 |

Each metric first scores individual pages. The site columns average within a site, then give each site equal weight. That limits the influence of one publisher with 20 improved pages. We retained the original Trafilatura scores for context. Comparing a tuned reader with those scores cannot establish a lead on new publishers.

## What did the filter lose?

The new output contained 16,071 fewer tokens outside the references, but it also lost 94 reference matches on 18 pages. The net improvement in precision raised both word and four-token F1 on every changed page. Some removed text may be relevant, especially in a curated roundup. Multiset counts alone cannot locate missing sentences. The [page differences](preview-deltas.json) include every changed digest, both scores and both token counts as differences.

| Site digest prefix | Changed pages | Pages with lost matches | Fewer matches | Fewer unmatched tokens |
| --- | ---: | ---: | ---: | ---: |
| 548f593160 | 3 | 3 | 12 | 1,194 |
| e693e605d8 | 20 | 15 | 82 | 14,877 |

## Did the reader lose complete sentences?

We checked the lines removed from the 23 articles. All 23 titles stayed the same. The new output still contained each of the 145 complete reference paragraphs and 348 sentence fragments that matched before. At the word level, 84 of the 94 lost occurrences still had another copy on the same page. We lost seven matching pairs of words and one matching triple. No four-word match disappeared.

An independent HTML parse matched 1,009 of the 1,113 removed lines to linked list items. Another check found 1,051 removed lines repeated on a different affected page from the same site. These counts overlap. A line that failed the list check contained at most five tokens.

The [diagnostic](preview_losses.py) compares normalized token sequences. It looks for plain reference paragraphs with no nested markup and splits them at sentence punctuation followed by whitespace. A second copy elsewhere can preserve a match. Neither the [counts](preview-losses.json) nor the F1 scores guarantee that every relevant fragment survived.

## Repeat the comparison

At the repository root, recompute the two reports against the original 0.28 scores. The comparison checks all stored counts and accounts for unchanged pages before producing the differences.

```sh
d=benchmarks/daniel
python3 -I -B "$d/test_compare.py"
python3 -I -B "$d/development.py" --verify "$d/previews.json"
python3 -I -B "$d/compare.py" "$d/development.json" "$d/previews.json" |
  cmp - "$d/preview-deltas.json"
```

For a complete replay, [prepare the original archive and Python environment](DEVELOPMENT.md#verify-the-comparison). Run the 0.35 binary as `./spider`. To check 0.34, use that executable and replace `previews.json` with `development.json`.

```sh
"$py" -I -B benchmarks/daniel/development.py \
  --replay benchmarks/daniel/previews.json \
  --archive "$work/waddle.tar.gz" --spider ./spider
```

To inspect the lost matches, set `prior` to the absolute path of the 0.34 binary. Use the 0.35 binary at `./spider`. The script checks both article hashes on each changed page and writes counts without source text. The executable digests can differ between builds.

```sh
d=benchmarks/daniel
"$py" -I -B "$d/preview_losses.py" --archive "$work/waddle.tar.gz" \
  --changes "$d/preview-deltas.json" --before "$prior" --after ./spider \
  --reports "$d/development.json" "$d/previews.json"
```
