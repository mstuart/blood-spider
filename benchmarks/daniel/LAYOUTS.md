# Prose extraction on older news layouts

Spider 0.40.0 improved word F1 on **20 of 1,171 DAnIEL pages** in both plain text and Markdown. The other 1,151 pages tied with [0.39.0](PROSE.md). On this 2011–2012 sample, the [original Spider article reader and Trafilatura](RESULTS.md) still scored higher on average. Both collections below are development data. Test the readers on a sample of your own archive before choosing one.

On pages without explicit story markup, [`prose`](../../docs/query.md#read-the-body-of-a-story) can now recover lines separated by `<br>` inside a single `<div>` that also contains a block such as a dateline. It can also trim short groups of links before or after a group of substantial paragraphs. Check the first and last paragraphs for missing text and stray navigation.

## Compare the readers

The [0.40.0 report](layouts40.json) gives each of the 385 sites equal weight. The last column compares each 0.40.0 prose mode with its 0.39.0 counterpart. The [paired 95% intervals](EXPERIMENT.md#score-and-verify) resample whole sites 10,000 times and describe variation within this sample.

| Reader | Word F1 | Four-token F1 | Word F1 change from 0.39.0 (95% interval) |
| --- | ---: | ---: | ---: |
| Prose text 0.40.0 | 0.8116 | 0.7997 | +0.0120 (+0.0047 to +0.0209) |
| Prose Markdown 0.40.0 | 0.8068 | 0.7946 | +0.0118 (+0.0046 to +0.0205) |
| Prose text 0.39.0 | 0.7996 | 0.7859 | |
| Prose Markdown 0.39.0 | 0.7950 | 0.7811 | |
| Spider 0.28.0 `article --text` | 0.8785 | 0.8698 | |
| Trafilatura 2.4.0 text | 0.8535 | 0.8419 | |

The [scorer](PROSE.md#how-the-comparison-works) counts repeated words and consecutive four-token sequences against the same plain text references. It scores the text of rendered Markdown, so formatting and link destinations need separate checks. Both versions returned empty output on the same eight pages in each mode. Those pages scored zero.

## Inspect the changes

The same 20 pages across 15 sites improved on both metrics in both modes. On 15 pages, both matching and unmatched word counts rose. The other five lost unmatched words. On the page whose digest starts with `76fec65`, both modes lost one match and dropped 130 unmatched words, raising F1.

| Mode | Matches gained | Matches lost | Net matches | Unmatched words added | Unmatched words removed | Net unmatched words |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Text | 5,658 | 1 | +5,657 | 797 | 278 | +519 |
| Markdown | 5,649 | 1 | +5,648 | 1,034 | 278 | +756 |

On the [newer sample of 191 articles from 97 sites](../publishers/PROSE.md), [0.40.0](../publishers/layouts40.json) matched [0.39.0](../publishers/prose.json) on every status, token count, and output digest. Site mean word F1 stayed at 0.9447 for text and 0.9446 for Markdown.

## Verify the saved reports offline

Run from the repository root with Python 3.12. Only the standard library and files in the checkout are required. The first command prints the comparisons with article and Trafilatura. Add `--pages` to the second command to inspect individual changes by digest. Look for `candidate_minus_earlier` in the publisher results.

```sh
d=benchmarks/daniel
p=benchmarks/publishers
python3 -I -B -S "$d/prose.py" --verify "$d/layouts40.json"
python3 -I -B -S "$d/compare_prose.py" "$d/prose.json" "$d/layouts40.json"
python3 -I -B -S "$p/prose.py" --verify "$p/layouts40.json" --against "$p/prose.json"
```

## Measure a build offline

Prepare the [Waddle archive](README.md#reproduce-the-audit) and the [publisher archive and Python environment](../publishers/README.md#reproduce-the-selection) outside Git. Keep `$d` and `$p` from above. Use `$work` for the archive directory and `$py` for the pinned CPython 3.12.14 executable on Linux x86-64. Set `$candidate` to the Spider build to test and `$baseline` to the official Linux x86-64 Spider 0.37.0 executable for the publisher comparison.

Disable network access and choose unused output paths. Both runners call `spider prose FILE --large-file` on saved HTML and repeat with `--markdown`.

```sh
"$py" -I -B "$d/prose.py" --measure "$work/daniel-new.json" \
  --archive "$work/waddle.tar.gz" --spider "$candidate"
"$py" -I -B "$p/prose.py" --measure "$work/publishers-new.json" \
  --source "$work/news.tar.gz" --binary "$candidate" --baseline-binary "$baseline"
```

To compare the new build with 0.39.0, substitute these two output paths for the corresponding `layouts40.json` paths in the verification commands.
