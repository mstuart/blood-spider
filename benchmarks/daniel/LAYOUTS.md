# Prose extraction on older news layouts

## What changed in 0.46?

The [0.46 reader](layouts46.json) separates adjacent table headings. On one English article and one Russian article, the plain-text scores fell because splitting the text into more words added no reference matches. Replaying the two pages against [0.45](layouts45.json) showed that only spaces changed. The new boundaries added two tokens on one page and 25 on the other. The number of matching words and four-word sequences stayed the same. Site-average word F1 dropped from 0.822605 to 0.822588.

All 1,171 Markdown outputs and the other 1,169 plain-text outputs matched 0.45. If you consume the plain text, check for tables in the middle of a story.

```sh
d=benchmarks/daniel
python3 -IBS "$d/compare_prose.py" "$d/layouts45.json" "$d/layouts46.json"
```

## Which pages changed in 0.45?

The [0.45 prose reader](layouts45.json) skips a block of links when the only text outside the links is spacing. Nonbreaking spaces and ordinary spaces now give the same result in the [navigation tests](../../src/prose_padding_tests.blood).

Compared with [0.44](layouts44.json), both modes improved word F1 on 19 pages, scored lower on one and tied on 1,151. Text removed 482 extra words and Markdown removed 492. Each lost 13 matching words across two Chinese pages. One of those pages scored higher overall. On the page that scored lower, Spider dropped a group of 20 links. The result went from 240 words with 90 matches to 182 words with 79 matches.

The [occurrence check](layout_losses.py) replayed all 20 changed pages against the complete references. Neither mode lost any matching sequences of two, three or four consecutive words. Shared vocabulary can account for isolated matches. A link can still contain useful information. Check linked passages when you process a new archive.

The average word F1 across the 385 sites rose from 0.82245 to 0.82260 for text and from 0.81756 to 0.81774 for Markdown. Trafilatura still scored higher on this development sample. Eight pages still returned no body.

Verify the saved measurements with the standard library.

```sh
d=benchmarks/daniel
python3 -IBS "$d/test_layout_losses.py"
python3 -IBS "$d/compare_prose.py" "$d/layouts44.json" "$d/layouts45.json"
```

To check individual matches, use the [DAnIEL comparison environment](README.md) with network access disabled. Supply the original archive and both executables.

```sh
"$py" -IB "$d/layout_losses.py" --padding --archive "$work/waddle.tar.gz" \
  --before "$spider044" --after "$spider045"
```

## Check for regressions in 0.44

[Spider 0.44](layouts44.json) matched [0.43](layouts43.json) on all 1,171 pages in both modes, including eight empty results. Mean word F1 across sites remained 0.82245 for text and 0.81756 for Markdown. For this archive, try the [article reader](RESULTS.md) first.

An earlier experiment ignored Unicode spacing across the whole document. It improved word F1 for 67 plain text results but reduced it for eight. Ten pages lost a total of 365 matching words. The released rule handles spacer paragraphs only in marked news bodies. It keeps both [Russian news improvements](../ispras/RESULTS.md#what-changed-in-044) without changing the older articles.

```sh
d=benchmarks/daniel
python3 -IBS "$d/compare_prose.py" "$d/layouts43.json" "$d/layouts44.json"
```

## Which pages changed in 0.43?

Five Chinese pages from one site scored higher on word F1 in [0.43](layouts43.json) than [0.42](layouts42.json). The other 1,166 tied, including eight empty results. Both prose modes dropped 87 extra tokens. Three pages also lost one matching token each. Site mean word F1 changed from 0.82242 to 0.82245 for text and from 0.81753 to 0.81756 for Markdown. These pages are development data.

```sh
d=benchmarks/daniel
python3 -IBS "$d/compare_prose.py" "$d/layouts42.json" "$d/layouts43.json"
```

## Which pages changed in 0.42?

Spider can now keep an opening paragraph in its own table row and separate a marked story from a menu in the same cell. Compare the [0.42 report](layouts42.json) with [0.41](layouts41.json). Both plain text and Markdown improved word and four-token F1 on **16 pages from three sites**. The other 1,155 tied, including eight empty results. Fourteen improvements were in Chinese, one in English and one in Russian.

| Prose mode | Word F1 by site, 0.41 → 0.42 | Paired 95% interval for the change | Reference tokens gained / lost | Extra tokens added / removed |
| --- | ---: | ---: | ---: | ---: |
| Text | 0.8219 → 0.8224 | 0.0000 to +0.0016 | 13 / 5 | 1 / 286 |
| Markdown | 0.8169 → 0.8175 | 0.0000 to +0.0018 | 13 / 6 | 1 / 309 |

The gain comes mostly from dropping unrelated text. On one page, that also dropped words from the reference. Check the opening paragraph before you apply the reader to an archive. Both intervals include a tie. The [191 newer pages](../publishers/PROSE.md#check-for-regressions-in-042) showed no change.

```sh
d=benchmarks/daniel
python3 -IBS "$d/compare_prose.py" "$d/layouts41.json" "$d/layouts42.json"
```

## Which pages changed in 0.41?

Compared with [0.40.0](layouts40.json), Spider 0.41.0 improved word F1 and four-token F1 on **39 of 1,171 DAnIEL pages** across 22 sites. Plain text and Markdown improved on the same pages. On the other 1,132 pages, all statuses, counts, and output digests stayed the same. The [original Spider article reader and Trafilatura](RESULTS.md) still had higher average scores on this 2011–2012 sample.

Older news sites sometimes nest a table with the story inside a larger cell with navigation links. [`prose`](../../docs/query.md#read-the-body-of-a-story) can narrow the selection to one inner cell if it contains substantial text and no other paragraphs compete with it. This can leave out the headline along with the navigation. If you need the title, try [`article`](../../docs/articles.md) and check the opening paragraphs against the original page.

## Compare the readers

The [0.41.0 report](layouts41.json) gives each of the 385 sites equal weight. The last column compares each prose mode with the same mode in the previous version. The [paired 95% intervals](EXPERIMENT.md#score-and-verify) resample whole sites 10,000 times. Both collections on this page are development data. Test the readers on a sample of your own archive before choosing one.

| Reader | Word F1 | Four-token F1 | Word F1 change from previous version (95% interval) |
| --- | ---: | ---: | ---: |
| Prose text 0.41.0 | 0.8219 | 0.8102 | +0.0102 (+0.0052 to +0.0161) |
| Prose Markdown 0.41.0 | 0.8169 | 0.8050 | +0.0102 (+0.0052 to +0.0161) |
| Prose text 0.40.0 | 0.8116 | 0.7997 | +0.0120 (+0.0047 to +0.0209) |
| Prose Markdown 0.40.0 | 0.8068 | 0.7946 | +0.0118 (+0.0046 to +0.0205) |
| Prose text 0.39.0 | 0.7996 | 0.7859 | |
| Prose Markdown 0.39.0 | 0.7950 | 0.7811 | |
| Spider 0.28.0 `article --text` | 0.8785 | 0.8698 | |
| Trafilatura 2.4.0 text | 0.8535 | 0.8419 | |

The [scorer](PROSE.md#how-the-comparison-works) counts repeated words and consecutive four-token sequences against the same plain text references. It scores the text of rendered Markdown, so formatting and link destinations need separate checks. All three prose versions returned empty output on the same eight pages in each mode. Those pages scored zero.

On the [newer sample of 191 articles from 97 sites](../publishers/PROSE.md), [0.41.0](../publishers/layouts41.json) matched [0.40.0](../publishers/layouts40.json) on every status, token count, and output digest. Site mean word F1 stayed at 0.9447 for text and 0.9446 for Markdown.

## Which words did 0.41.0 lose?

On 38 of the 39 changed pages, Spider returned fewer unmatched words. On 31 of those pages, it also matched fewer reference words, but the gain in precision outweighed the loss in recall. Only one page gained matches. Both modes added 160 matches and 15 unmatched words on that page.

| Mode | Matches gained | Matches lost | Net matches | Unmatched words added | Unmatched words removed | Net unmatched words |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Text | 160 | 345 | −185 | 15 | 8,625 | −8,610 |
| Markdown | 160 | 336 | −176 | 15 | 8,581 | −8,566 |

We replayed both builds on all 39 changed pages and checked the counts and output digests against the saved reports. On **29 pages**, both modes lost a match for the complete first reference paragraph. On 25 of those pages, the paragraph also appeared in the HTML `<title>` after tokenization.

Of the 335 later reference paragraphs, both modes kept all 328 that matched in full before and gained five on one page. When we excluded the first paragraph from each reference, neither mode lost a single-word match or a four-token match. The [paragraph check](layout_losses.py) looks for consecutive tokens anywhere in the output. A repeated passage can preserve a match, and the first paragraph can include more than a headline. The scores above use the full references.

## What changed in 0.40.0?

Spider 0.40.0 recovered lines separated by `<br>` inside a single `<div>` and trimmed short groups of links around substantial paragraphs. Compared with [0.39.0](PROSE.md), both modes improved on 20 pages across 15 sites and tied on the other 1,151 pages. On 15 pages, both matching and unmatched word counts rose. The other five lost unmatched words. On the page whose digest starts with `76fec65`, both modes lost one match and dropped 130 unmatched words, raising F1.

| Mode | Matches gained | Matches lost | Net matches | Unmatched words added | Unmatched words removed | Net unmatched words |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Text | 5,658 | 1 | +5,657 | 797 | 278 | +519 |
| Markdown | 5,649 | 1 | +5,648 | 1,034 | 278 | +756 |

## Verify the saved reports offline

Run from the repository root with Python 3.12. Only the standard library and files in the checkout are required. The first Python command prints the comparisons with article and Trafilatura. Add `--pages` to `compare_prose.py` to inspect individual changes by digest. Look for `candidate_minus_earlier` in the publisher results.

```sh
d=benchmarks/daniel
p=benchmarks/publishers
python3 -I -B -S "$d/prose.py" --verify "$d/layouts41.json"
python3 -I -B -S "$d/compare_prose.py" "$d/layouts40.json" "$d/layouts41.json"
python3 -I -B -S "$p/prose.py" --verify "$p/layouts41.json" --against "$p/layouts40.json"
```

## Replay the paragraph check

Prepare the [Waddle archive](README.md#reproduce-the-audit) and [Python environment](PROSE.md#replay-or-measure-a-build) outside the checkout. Keep `$d` from above. Set `$before` and `$after` to your 0.40.0 and 0.41.0 executables, respectively. Disable network access before running the check.

```sh
"$py" -I -B "$d/layout_losses.py" --archive "$work/waddle.tar.gz" \
  --before "$before" --after "$after"
```

The script checks each changed output against the corresponding report and prints counts without page text. Expect `first_lost` to be 29 and `later_lost` to be 0 in both modes.

## Measure a build offline

Prepare the [Waddle archive](README.md#reproduce-the-audit) and the [publisher archive and Python environment](../publishers/README.md#reproduce-the-selection) outside Git. Keep `$d` and `$p` from above. Use `$work` for the archive directory and `$py` for the pinned CPython 3.12.14 executable on Linux x86-64. Set `$candidate` to the Spider build to test and `$baseline` to the official Linux x86-64 Spider 0.37.0 executable for the publisher comparison.

Disable network access and choose unused output paths. Both runners call `spider prose FILE --large-file` on saved HTML and repeat with `--markdown`.

```sh
"$py" -I -B "$d/prose.py" --measure "$work/daniel-new.json" \
  --archive "$work/waddle.tar.gz" --spider "$candidate"
"$py" -I -B "$p/prose.py" --measure "$work/publishers-new.json" \
  --source "$work/news.tar.gz" --binary "$candidate" --baseline-binary "$baseline"
```

To compare the new build with 0.40.0, substitute these two output paths for the corresponding `layouts41.json` paths in the verification commands.
